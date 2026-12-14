"""Pipeline 1's issue, from its report: the laws of the place's a reviewer can act on, or nothing collected."""

from typing import Any, Optional

from core import required_laws
from shared.schemas import LawKind
from shared.utils.run_reports import GoverningLawReport, MissDetail, Missing
from .issue import Issue, LawMissIssue, SourceBlockedIssue


def governing_law_issue(report: GoverningLawReport, required_kinds: list[LawKind]) -> Optional[Issue]:
    """Invariant: only a law a reviewer can act on files an issue."""
    missing_kinds = required_laws.missing_kinds(report.laws, required_kinds)
    if report.stored_anything and not report.uncollected and not missing_kinds:
        return None
    missing = Missing.LAW if report.stored_anything else Missing.EVERYTHING
    detail = MissDetail(
        missing=missing, tried=report.uncollected, skipped_urls=[], laws=report.laws, missing_kinds=missing_kinds
    )
    if report.blocked:
        return SourceBlockedIssue(data=detail)
    return LawMissIssue(data=detail)


def read(data: dict[str, Any], required_kinds: list[LawKind]) -> Optional[Issue]:
    return governing_law_issue(GoverningLawReport.model_validate(data), required_kinds)
