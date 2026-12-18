"""One handler per state of GOVERNING_LAW_COLLECTOR_TRANSITIONS. Each takes the context and
answers it with the next state; the engine checks the answer against the graph."""

from functools import partial
from http import HTTPStatus
from typing import List

import httpx
import services.civicpatch_api as civicpatch_api
from ..schemas import GoverningLawCollectorContext, GoverningLawCollectorState, LawParts
from .. import found_laws, law_check, law_outcome, parts, pick, read, zip_parts
from converters.page import FetchedPage

from ..schemas import ReadPage
from shared.schemas import CollectedLaw, Law, LawDocument, LawPartLink, PipelineRunLimits, SavedLaw
from shared.utils.law_zip import is_law_zip
from shared.utils.pipeline_steps import GoverningLawCollectorStep
from shared.utils.run_reports import TriedReason, TriedUrl, UnverifiedMark
from shared.utils.statuses import PipelineRunStatus
from utils.concurrency import gather_capped, results_or_raise
from utils.log_utils import PipelineRunLogger

Step = tuple[GoverningLawCollectorContext, GoverningLawCollectorState]
PartRead = str | ReadPage


def _next(context: GoverningLawCollectorContext, **data_updates) -> GoverningLawCollectorContext:
    return context.model_copy(update={"data": context.data.model_copy(update=data_updates)})


async def start(_limits: PipelineRunLimits, _logger: PipelineRunLogger, context: GoverningLawCollectorContext, _client: httpx.AsyncClient) -> Step:
    return context, GoverningLawCollectorStep.FIND_SOURCES


async def find_sources(_limits: PipelineRunLimits, logger: PipelineRunLogger, context: GoverningLawCollectorContext, client: httpx.AsyncClient) -> Step:
    """Each law's table of contents, read, checked and its parts picked; a law that fails is tried, with why."""
    config = context.data.config
    law_parts: List[LawParts] = []
    tried: List[TriedUrl] = []
    for law in config.laws:
        try:
            law_parts.append(await _law_parts(law, context, client, logger))
        except read.Unread as unread:
            tried.append(TriedUrl(url=law.url, reason=unread.reason))
    logger.info(f"{len(law_parts)} of {len(config.laws)} law(s) read, {sum(len(found.part_links) + len(found.zipped) for found in law_parts)} part(s)")
    laws = [law.law() for law in config.laws]
    found = _found_laws(config.laws, law_parts, logger)
    next_context = _next(context, law_parts=law_parts, tried=tried, uncollected=list(tried), laws=laws, found_laws=found)
    return next_context, GoverningLawCollectorStep.STORE_SOURCES


def _found_laws(laws: List[CollectedLaw], law_parts: List[LawParts], logger: PipelineRunLogger) -> List[Law]:
    chapters = found_laws.charter_chapters(laws, law_parts)
    if chapters.ambiguous:
        logger.warning(f"{len(chapters.found)} chapters titled as a charter, none saved: {[chapter.url for chapter in chapters.found]}")
    for charter in chapters.saved:
        logger.info(f"{charter.url}: the charter, found in {charter.source_url}")
    return chapters.saved


async def _law_parts(
    law: CollectedLaw, context: GoverningLawCollectorContext, client: httpx.AsyncClient, logger: PipelineRunLogger
) -> LawParts:
    """Raises Unread with why the law could not be read. A law's text stands for the whole law: no parts."""
    run_id, ocdid, place = context.pipeline_run_id, context.data.jurisdiction_ocdid, context.data.config.name
    if law.text is not None:
        return await _text_parts(law, law.text, context, client, logger)
    toc = await _table_of_contents(law, client, logger)
    await _check(law, toc, context, logger)
    try:
        part_links = await pick.pick(toc.page, pick.law_name(law, place, ocdid), run_id, ocdid, logger)
    except pick.Unpicked as unpicked:
        logger.warning(f"{law.url}: parts not picked, {unpicked.why}")
        raise
    return LawParts(law=law, part_links=part_links, whole=None if part_links else toc)


async def _text_parts(
    law: CollectedLaw, text: LawDocument, context: GoverningLawCollectorContext, client: httpx.AsyncClient, logger: PipelineRunLogger
) -> LawParts:
    file = await _added_file(law, text, client, logger)
    if not is_law_zip(file.body):
        whole = await read.read_file(file, logger)
        await _check(law, whole, context, logger)
        return LawParts(law=law, part_links=[], whole=whole)
    zipped = await zip_parts.read_zip(file, logger)
    await _check(law, zip_parts.checked_part(zipped).read, context, logger)
    return LawParts(law=law, part_links=[], zipped=zipped)


async def _table_of_contents(law: CollectedLaw, client: httpx.AsyncClient, logger: PipelineRunLogger) -> ReadPage:
    """A copy of the law's url stands for that page only: its parts are still found and read from the web."""
    if law.url_copy is None:
        return await read.read(law.url, logger)
    return await read.read_file(await _added_file(law, law.url_copy, client, logger), logger)


async def _added_file(law: CollectedLaw, document: LawDocument, client: httpx.AsyncClient, logger: PipelineRunLogger) -> FetchedPage:
    """Contract: raises Unread when the document is gone since the run was told of it."""
    try:
        file = await civicpatch_api.get_document_file(client, document.id)
    except httpx.HTTPStatusError as error:
        if error.response.status_code != HTTPStatus.NOT_FOUND:
            raise
        logger.warning(f"{law.url}: the document added {document.created_at:%Y-%m-%d} is gone")
        raise read.Unread(law.url, TriedReason.FAILED) from error
    logger.info(f"{law.url}: reading the document added {document.created_at:%Y-%m-%d} in place of the web")
    return FetchedPage(url=law.url, content_type=file.content_type, body=file.body, by_browser=False)


async def _check(law: CollectedLaw, page: ReadPage, context: GoverningLawCollectorContext, logger: PipelineRunLogger) -> None:
    """Raises Unread when the page is not the law it was saved as."""
    run_id, ocdid, place = context.pipeline_run_id, context.data.jurisdiction_ocdid, context.data.config.name
    if not await law_check.is_the_law(law.kind, page.markdown, page.page.url, place, run_id, ocdid):
        logger.warning(f"{law.url}: not the {law.kind.value} it was saved as")
        raise read.Unread(law.url, TriedReason.NOT_THE_TARGET)


async def store_sources(_limits: PipelineRunLimits, logger: PipelineRunLogger, context: GoverningLawCollectorContext, client: httpx.AsyncClient) -> Step:
    """A miss is not a failed run: cp.org files its issue from the context the engine sends."""
    stored_ids: List[str] = []
    tried: List[TriedUrl] = list(context.data.tried)
    uncollected: List[TriedUrl] = list(context.data.uncollected)
    unverified: List[UnverifiedMark] = list(context.data.unverified_marks)
    for found in context.data.law_parts:
        stored, unread = await _stored_versions(found, context.pipeline_run_id, client, logger)
        stored_ids.extend(stored)
        unverified.extend(_unverified(found, logger))
        tried.extend(unread)
        needs_a_reviewer = law_outcome.uncollected(found.law.url, unread)
        if needs_a_reviewer is not None:
            uncollected.append(needs_a_reviewer)
    next_context = _next(context, law_version_ids=stored_ids, tried=tried, uncollected=uncollected, unverified_marks=unverified)
    return next_context, PipelineRunStatus.SUCCESS


def _unverified(found: LawParts, logger: PipelineRunLogger) -> List[UnverifiedMark]:
    marks = zip_parts.unverified_marks(found.zipped)
    for mark in marks:
        logger.warning(f"{mark.source_url}: its form_of_government quote is not in its text, so it is stored unmarked")
    return marks


async def _stored_versions(
    found: LawParts, pipeline_run_id: str, client: httpx.AsyncClient, logger: PipelineRunLogger
) -> tuple[List[str], List[TriedUrl]]:
    """Invariant: the parts are saved before any is read, so a run that stops still leaves the whole table of contents."""
    if found.zipped:
        return await _stored_zip(found, pipeline_run_id, client), []
    listed = [LawPartLink(url=link.url, name=parts.part_name(link)) for link in found.part_links]
    saved_parts = await civicpatch_api.save_parts(client, found.law.id, listed, pipeline_run_id)
    if found.whole is not None:
        stored = await _store(client, found.law.id, found.law.url, found.whole, pipeline_run_id)
        return [stored["id"]], []
    reads: List[tuple[SavedLaw, PartRead]] = []
    for part in saved_parts:
        outcome = await _read_part(part, client, logger)
        if isinstance(outcome, TriedUrl):
            # Invariant: a law is stored whole or not at all, so its first unread part ends it.
            return [], [outcome]
        reads.append((part, outcome))
    return await _store_parts(reads, pipeline_run_id, client), []


async def _stored_zip(found: LawParts, pipeline_run_id: str, client: httpx.AsyncClient) -> List[str]:
    """Contract: save_parts answers the parts in the order sent, so each lines up with its entry."""
    listed = [zip_parts.part_link(zipped) for zipped in found.zipped]
    saved_parts = await civicpatch_api.save_parts(client, found.law.id, listed, pipeline_run_id)
    stores = [
        partial(_stored_id, client, part.id, zipped.entry.source_url, zipped.read, pipeline_run_id)
        for part, zipped in zip(saved_parts, found.zipped, strict=True)
    ]
    return results_or_raise(await gather_capped(stores))


async def _read_part(part: SavedLaw, client: httpx.AsyncClient, logger: PipelineRunLogger) -> PartRead | TriedUrl:
    """Contract: a version cp.org checked within a day (`CHECKED_WITHIN`) stands in for reading the part again."""
    checked = await civicpatch_api.get_checked_law_version(client, part.id)
    if checked is not None:
        return checked["id"]
    try:
        return await read.read(part.url, logger)
    except read.Unread as unread:
        return TriedUrl(url=unread.url, reason=unread.reason)


async def _store_parts(reads: List[tuple[SavedLaw, PartRead]], pipeline_run_id: str, client: httpx.AsyncClient) -> List[str]:
    stores = [partial(_read_part_id, client, part, outcome, pipeline_run_id) for part, outcome in reads]
    return results_or_raise(await gather_capped(stores))


async def _read_part_id(client: httpx.AsyncClient, part: SavedLaw, outcome: PartRead, pipeline_run_id: str) -> str:
    if isinstance(outcome, str):
        return outcome
    return await _stored_id(client, part.id, part.url, outcome, pipeline_run_id)


async def _stored_id(client: httpx.AsyncClient, law_id: str, source_url: str, read_page: ReadPage, pipeline_run_id: str) -> str:
    stored = await _store(client, law_id, source_url, read_page, pipeline_run_id)
    return stored["id"]


async def _store(client: httpx.AsyncClient, law_id: str, source_url: str, read_page: ReadPage, pipeline_run_id: str) -> dict:
    page = read_page.page
    return await civicpatch_api.store_law_version(
        client, law_id, source_url, read_page.markdown, page.body, page.content_type, pipeline_run_id
    )


async def send_error(_limits: PipelineRunLimits, _logger: PipelineRunLogger, context: GoverningLawCollectorContext, _client: httpx.AsyncClient) -> Step:
    return context, PipelineRunStatus.ERROR


TRANSITION_MAP = {
    PipelineRunStatus.INIT: start,
    GoverningLawCollectorStep.FIND_SOURCES: find_sources,
    GoverningLawCollectorStep.STORE_SOURCES: store_sources,
    PipelineRunStatus.SEND_ERROR: send_error,
}
