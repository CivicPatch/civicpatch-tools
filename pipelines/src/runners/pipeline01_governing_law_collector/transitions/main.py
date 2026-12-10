"""One handler per state of GOVERNING_LAW_COLLECTOR_TRANSITIONS. Each takes the context and
answers it with the next state; the engine checks the answer against the graph."""

from datetime import datetime, timezone
from typing import List, Optional

import httpx
import services.civicpatch_api as civicpatch_api
from ..schemas import GoverningLawCollectorContext, GoverningLawCollectorState, LawParts
from .. import law_check, pick, read
from ..schemas import ReadPage
from shared.schemas import FoundBy, GoverningLaw, GoverningLawKind, JurisdictionExtras, LawKind, PipelineRunLimits, SavedLaw
from shared.utils.layered_config import resolve_classification
from shared.utils.pipeline_steps import GoverningLawCollectorStep
from shared.utils.run_reports import TriedReason, TriedUrl
from shared.utils.statuses import PipelineRunStatus
from utils import cost_utils
from utils.log_utils import PipelineRunLogger

Step = tuple[GoverningLawCollectorContext, GoverningLawCollectorState]


def _next(context: GoverningLawCollectorContext, **data_updates) -> GoverningLawCollectorContext:
    return context.model_copy(update={"data": context.data.model_copy(update=data_updates)})


async def start(_limits: PipelineRunLimits, _logger: PipelineRunLogger, context: GoverningLawCollectorContext, _client: httpx.AsyncClient) -> Step:
    return context, GoverningLawCollectorStep.FIND_SOURCES


async def find_sources(_limits: PipelineRunLimits, logger: PipelineRunLogger, context: GoverningLawCollectorContext, _client: httpx.AsyncClient) -> Step:
    """Each law's table of contents, read, checked and its parts picked; a law that fails is tried, with why."""
    config = context.data.config
    law_parts: List[LawParts] = []
    tried: List[TriedUrl] = []
    for law in config.laws:
        try:
            law_parts.append(await _law_parts(law, context, logger))
        except read.Unread as unread:
            tried.append(TriedUrl(url=law.url, reason=unread.reason))
    classification = resolve_classification(config.governing_law, config.name, None) if config.governing_law else None
    logger.info(f"{len(law_parts)} of {len(config.laws)} law(s) read, {sum(len(found.part_urls) for found in law_parts)} part(s)")
    next_context = _next(context, classification=classification, law_parts=law_parts, tried=tried, laws=[law.law() for law in config.laws])
    return next_context, GoverningLawCollectorStep.STORE_SOURCES


async def _law_parts(law: SavedLaw, context: GoverningLawCollectorContext, logger: PipelineRunLogger) -> LawParts:
    """Raises Unread with why the law could not be read."""
    run_id, ocdid, place = context.pipeline_run_id, context.data.jurisdiction_ocdid, context.data.config.name
    toc = await read.read(law.url, logger)
    if not await law_check.is_the_law(law.kind, toc.markdown, toc.page.url, place, run_id, ocdid):
        logger.warning(f"{law.url}: not the {law.kind.value} it was saved as")
        raise read.Unread(law.url, TriedReason.NOT_THE_TARGET)
    try:
        part_urls = await pick.pick(toc.page, pick.law_name(law, place, ocdid), run_id, ocdid, logger)
    except pick.Unpicked as unpicked:
        logger.warning(f"{law.url}: parts not picked, {unpicked.why}")
        raise
    return LawParts(law=law, part_urls=part_urls, whole=None if part_urls else toc)


async def store_sources(_limits: PipelineRunLimits, logger: PipelineRunLogger, context: GoverningLawCollectorContext, client: httpx.AsyncClient) -> Step:
    charter: List[str] = []
    general_law: List[str] = []
    skipped: List[str] = []
    for found in context.data.law_parts:
        stored, unread = await _stored_versions(found, context.pipeline_run_id, client, logger)
        skipped.extend(unread)
        if found.law.kind == LawKind.CHARTER:
            charter.extend(stored)
        else:
            general_law.extend(stored)
    next_context = _next(context, charter_law_version_ids=charter, general_law_version_ids=general_law, skipped_urls=skipped)
    return next_context, GoverningLawCollectorStep.WRITE_GOVERNING_LAW


async def _stored_versions(
    found: LawParts, pipeline_run_id: str, client: httpx.AsyncClient, logger: PipelineRunLogger
) -> tuple[List[str], List[str]]:
    """The version ids stored for a law, and the part urls that could not be read."""
    if found.whole is not None:
        stored = await _store(client, found.law.id, found.law.url, found.whole, pipeline_run_id)
        return [stored["id"]], []
    stored_ids: List[str] = []
    unread: List[str] = []
    for url in found.part_urls:
        part = await civicpatch_api.save_part(client, found.law.id, url, pipeline_run_id)
        version_id = await _part_version_id(part, pipeline_run_id, client, logger)
        if version_id is None:
            unread.append(url)
        else:
            stored_ids.append(version_id)
    return stored_ids, unread


async def _part_version_id(part: SavedLaw, pipeline_run_id: str, client: httpx.AsyncClient, logger: PipelineRunLogger) -> Optional[str]:
    """A part a run checked within a day is taken as it is, else read and stored. None when it could not be read."""
    checked = await civicpatch_api.get_checked_law_version(client, part.id)
    if checked is not None:
        return checked["id"]
    try:
        page = await read.read(part.url, logger)
    except read.Unread:
        return None
    stored = await _store(client, part.id, part.url, page, pipeline_run_id)
    return stored["id"]


async def _store(client: httpx.AsyncClient, law_id: str, source_url: str, read_page: ReadPage, pipeline_run_id: str) -> dict:
    page = read_page.page
    return await civicpatch_api.store_law_version(
        client, law_id, source_url, read_page.markdown, page.body, page.content_type, pipeline_run_id
    )


async def write_governing_law(_limits: PipelineRunLimits, _logger: PipelineRunLogger, context: GoverningLawCollectorContext, client: httpx.AsyncClient) -> Step:
    governing_law = governing_law_from(context)
    await civicpatch_api.patch_jurisdiction_extras(
        client, context.data.jurisdiction_ocdid, JurisdictionExtras(extras_governing_law=governing_law)
    )
    # A miss is not a failed run: cp.org files its issue from the context the engine sends.
    return _next(context, governing_law=governing_law), PipelineRunStatus.SUCCESS


async def send_error(_limits: PipelineRunLimits, _logger: PipelineRunLogger, context: GoverningLawCollectorContext, _client: httpx.AsyncClient) -> Step:
    return context, PipelineRunStatus.ERROR


def governing_law_from(context: GoverningLawCollectorContext) -> GoverningLaw:
    """What the run stored decides the kind: a charter if one was stored, else general law if any other law was,
    else none found."""
    charter, general_law = context.data.charter_law_version_ids, context.data.general_law_version_ids
    kind = GoverningLawKind.CHARTER if charter else GoverningLawKind.GENERAL_LAW if general_law else GoverningLawKind.NONE_FOUND
    return GoverningLaw(
        kind=kind,
        classification=context.data.classification,
        found_by=FoundBy.LAWS,
        law_version_ids=[*charter, *general_law],
        collected_at=datetime.now(timezone.utc),
        cost_usd=cost_utils.total_cost(context.pipeline_run_id),
    )


TRANSITION_MAP = {
    PipelineRunStatus.INIT: start,
    GoverningLawCollectorStep.FIND_SOURCES: find_sources,
    GoverningLawCollectorStep.STORE_SOURCES: store_sources,
    GoverningLawCollectorStep.WRITE_GOVERNING_LAW: write_governing_law,
    PipelineRunStatus.SEND_ERROR: send_error,
}
