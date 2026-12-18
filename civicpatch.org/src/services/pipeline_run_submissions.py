"""What a collector run sends when it ends: its context and its model calls, in one zip. The calls are
recorded, a pipeline 1 run's found laws saved, its issues filed by `core.pipeline_run_issues` and the law versions it
read recorded."""

import json
import logging
import shutil
from collections.abc import Awaitable
from typing import Any
import zipfile

import database.laws as laws_db
import services.laws as laws_service
from core.law_versions import successful_run_report, versions_to_record
from core.pipeline_run_issues import NO_LAW_NEEDS, LawNeeds, run_issue
from core.pipeline_run_issues.governing_law import quote_issue
from core.required_laws import has_a_statute, missing_kinds, required_kinds
from database.governing_law import get_jurisdiction_name
from database.issues import upsert_issue
from database.law_versions import get_law_versions, get_newest_law_versions, record_law_versions_read
from database.pipeline_runs import get_pipeline_run
from database.required_laws import get_required_laws
from database.llm_calls import record_calls
from shared.schemas import JurisdictionLevel, LawKind
from shared.utils.id_utils import parse_jurisdiction_ocdid, state_jurisdiction_ocdid
from shared.utils.run_reports import GoverningLawReport
from shared.utils.statuses import PipelineRunKind

logger = logging.getLogger(__name__)

CONTEXT_FILE = "context.json"
COSTS_FILE = "costs.json"


async def handle_pipeline_run_submission(kind: PipelineRunKind, pipeline_run_id: str, zip_path: str, temp_dir: str) -> None:
    """Constraint: each step logs its own failure, so one never stops the next."""
    try:
        with zipfile.ZipFile(zip_path) as zipf:
            context = json.loads(zipf.read(CONTEXT_FILE))
            costs = json.loads(zipf.read(COSTS_FILE))
        report = successful_run_report(kind, context)
    except Exception:
        logger.exception(f"[{pipeline_run_id}] {kind} submission unreadable")
        return
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    await _step(pipeline_run_id, "LLM calls", _record_calls(pipeline_run_id, costs))
    if report is None:
        await _step(pipeline_run_id, "issue", _file_issue(kind, pipeline_run_id, context, NO_LAW_NEEDS))
        return
    await _step(pipeline_run_id, "found laws", _add_found_laws(pipeline_run_id, report))
    await _step(pipeline_run_id, "issue", _file_law_issue(kind, pipeline_run_id, context))
    await _step(pipeline_run_id, "quote issue", _file_quote_issue(pipeline_run_id, report))
    await _step(pipeline_run_id, "law versions", _record_versions(pipeline_run_id, report))


async def _step(pipeline_run_id: str, name: str, step: Awaitable[None]) -> None:
    try:
        await step
    except Exception:
        logger.exception(f"[{pipeline_run_id}] {name} not recorded")


async def _record_calls(pipeline_run_id: str, costs: dict[str, Any]) -> None:
    recorded = await record_calls(pipeline_run_id, costs["llm_costs"])
    logger.info(f"[{pipeline_run_id}] Recorded {recorded} LLM call(s)")


async def _file_issue(kind: PipelineRunKind, pipeline_run_id: str, context: dict[str, Any], needs: LawNeeds) -> None:
    issue = run_issue(kind, context, needs)
    if issue is not None:
        await upsert_issue(pipeline_run_id, issue)


async def _file_law_issue(kind: PipelineRunKind, pipeline_run_id: str, context: dict[str, Any]) -> None:
    try:
        needs = await _law_needs(pipeline_run_id)
    except Exception:
        logger.exception(f"[{pipeline_run_id}] required laws not read")
        needs = NO_LAW_NEEDS
    await _file_issue(kind, pipeline_run_id, context, needs)


async def _file_quote_issue(pipeline_run_id: str, report: GoverningLawReport) -> None:
    issue = quote_issue(report)
    if issue is not None:
        await upsert_issue(pipeline_run_id, issue)


async def _record_versions(pipeline_run_id: str, report: GoverningLawReport) -> None:
    law_version_ids = await _versions_to_record(pipeline_run_id, report)
    if law_version_ids:
        await record_law_versions_read(pipeline_run_id, law_version_ids)


async def _law_needs(pipeline_run_id: str) -> LawNeeds:
    jurisdiction_ocdid = await _run_jurisdiction(pipeline_run_id)
    return LawNeeds(
        required_kinds=await _required_kinds(jurisdiction_ocdid),
        state_statute_collected=await _state_statute_collected(jurisdiction_ocdid),
    )


async def _required_kinds(jurisdiction_ocdid: str) -> list[LawKind]:
    name = await get_jurisdiction_name(jurisdiction_ocdid)
    if name is None:
        return []
    rules = await get_required_laws(parse_jurisdiction_ocdid(jurisdiction_ocdid).state)
    saved = await laws_service.get_laws(jurisdiction_ocdid)
    return missing_kinds(saved, required_kinds(name, rules))


async def _state_statute_collected(jurisdiction_ocdid: str) -> bool:
    parsed = parse_jurisdiction_ocdid(jurisdiction_ocdid)
    if parsed.level == JurisdictionLevel.STATE:
        return False
    versions = await get_newest_law_versions(state_jurisdiction_ocdid(parsed.state))
    return has_a_statute(versions)


async def _add_found_laws(pipeline_run_id: str, report: GoverningLawReport) -> None:
    if not report.found_laws:
        return
    added = await laws_service.add_found_laws(await _run_jurisdiction(pipeline_run_id), report.found_laws)
    for law in added:
        logger.info(f"[{pipeline_run_id}] Saved the {law.kind.value} the run found: {law.url}")


async def _run_jurisdiction(pipeline_run_id: str) -> str:
    run = await get_pipeline_run(pipeline_run_id)
    assert run, "the run is submitting"
    return run["jurisdiction_ocdid"]


async def _versions_to_record(pipeline_run_id: str, report: GoverningLawReport) -> list[str]:
    if not report.tried:
        return report.law_version_ids
    jurisdiction_ocdid = await _run_jurisdiction(pipeline_run_id)
    laws = await laws_service.get_laws(jurisdiction_ocdid)
    parts = await laws_db.get_every_part([law.id for law in laws])
    read = await get_law_versions(report.law_version_ids)
    previous = await get_newest_law_versions(jurisdiction_ocdid)
    return versions_to_record([*laws, *parts], read, previous, report.tried)
