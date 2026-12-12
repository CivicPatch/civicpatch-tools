"""What each of a place's laws came to in its pipeline 1 runs, for the laws pane."""

from datetime import datetime

from core.documents import FailingRuns
from pydantic import BaseModel, ConfigDict
from schemas.laws import LawRead
from shared.schemas import LawVersion, SavedLaw
from shared.utils.run_reports import MissDetail, TriedReason, TriedUrl


class PendingLawIssue(BaseModel):
    """A place's pending pipeline 1 miss, and the runs in a row that filed one."""

    model_config = ConfigDict(frozen=True)

    detail: MissDetail
    # None when a later run finished filing nothing (it crashed, or its report is still on the way).
    failing: FailingRuns | None


def law_reads(
    laws: list[SavedLaw], parts: list[SavedLaw], versions: list[LawVersion], issue: PendingLawIssue | None
) -> list[LawRead]:
    """A law with parts is read as its parts, so its last read is theirs."""
    reads = []
    for law in laws:
        own_parts = [part for part in parts if part.part_of_law_id == law.id]
        read_ids = {law.id, *(part.id for part in own_parts)}
        failure = _failure(law, issue.detail.tried) if issue else None
        reads.append(
            LawRead(
                law_id=law.id,
                last_read_at=_last_read_at(read_ids, versions),
                parts=len(own_parts),
                failure=failure,
                failing_runs=issue.failing.runs if issue and issue.failing and failure else 0,
            )
        )
    return reads


def _last_read_at(law_ids: set[str], versions: list[LawVersion]) -> datetime | None:
    newest = None
    for version in versions:
        if version.law_id not in law_ids:
            continue
        if newest is None or version.last_checked_at > newest:
            newest = version.last_checked_at
    return newest


def _failure(law: SavedLaw, tried: list[TriedUrl]) -> TriedReason | None:
    for tried_url in tried:
        if tried_url.url == law.url:
            return tried_url.reason
    return None
