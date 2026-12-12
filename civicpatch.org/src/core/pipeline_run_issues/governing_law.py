"""Pipeline 1's issue, from its report: the laws of the place's a reviewer can act on, or nothing collected."""

from typing import Any, Optional

from shared.utils.run_reports import GoverningLawReport, MissDetail, Missing
from .issue import Issue, LawMissIssue, SourceBlockedIssue


def governing_law_issue(report: GoverningLawReport) -> Optional[Issue]:
    """Only the laws a reviewer can act on: a part that failed beside stored ones files nothing."""
    if report.stored_anything and not report.uncollected:
        return None
    missing = Missing.LAW if report.stored_anything else Missing.EVERYTHING
    detail = MissDetail(missing=missing, tried=report.uncollected, skipped_urls=[], laws=report.laws)
    if report.blocked:
        return SourceBlockedIssue(data=detail)
    return LawMissIssue(data=detail)


def read(data: dict[str, Any]) -> Optional[Issue]:
    return governing_law_issue(GoverningLawReport.model_validate(data))
