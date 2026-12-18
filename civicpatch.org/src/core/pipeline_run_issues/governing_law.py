"""Pipeline 1's issue, from its report: the laws of the place's a reviewer can act on, or nothing collected."""

from typing import Any, Optional

from core import required_laws
from pydantic import BaseModel, ConfigDict
from shared.schemas import LawKind
from shared.utils.run_reports import GoverningLawReport, MissDetail, Missing, UnverifiedMarksDetail
from .issue import Issue, LawMissIssue, QuoteMissIssue, SourceBlockedIssue


class LawNeeds(BaseModel):
    model_config = ConfigDict(frozen=True)

    required_kinds: list[LawKind]
    # Contract: the place's state's latest pipeline 1 run read a statute, so the place may have no law of its own.
    state_statute_collected: bool


NO_LAW_NEEDS = LawNeeds(required_kinds=[], state_statute_collected=False)


def governing_law_issue(report: GoverningLawReport, needs: LawNeeds) -> Optional[Issue]:
    """Invariant: only a law a reviewer can act on files an issue."""
    missing_kinds = required_laws.missing_kinds(report.laws, needs.required_kinds)
    has_a_law = report.stored_anything or needs.state_statute_collected
    if has_a_law and not report.uncollected and not missing_kinds:
        return None
    missing = Missing.LAW if has_a_law else Missing.EVERYTHING
    detail = MissDetail(
        missing=missing, tried=report.uncollected, skipped_urls=[], laws=report.laws, missing_kinds=missing_kinds
    )
    if report.blocked:
        return SourceBlockedIssue(data=detail)
    return LawMissIssue(data=detail)


def quote_issue(report: GoverningLawReport) -> Optional[QuoteMissIssue]:
    if not report.unverified_marks:
        return None
    return QuoteMissIssue(data=UnverifiedMarksDetail(unverified_marks=report.unverified_marks))


def read(data: dict[str, Any], needs: LawNeeds) -> Optional[Issue]:
    return governing_law_issue(GoverningLawReport.model_validate(data), needs)
