"""Pipeline 1's issue, from its report: a law of the place's that could not be collected, or nothing collected."""

from typing import Any, Optional

from shared.utils.run_reports import GoverningLawReport, MissDetail, Missing
from .issue import Issue, LawMissIssue, SourceBlockedIssue


def governing_law_issue(report: GoverningLawReport) -> Optional[Issue]:
    if report.stored_anything and not report.tried:
        return None
    missing = Missing.LAW if report.stored_anything else Missing.EVERYTHING
    detail = MissDetail(missing=missing, tried=report.tried, skipped_urls=report.skipped_urls, laws=report.laws)
    if report.blocked:
        return SourceBlockedIssue(data=detail)
    return LawMissIssue(data=detail)


def read(data: dict[str, Any]) -> Optional[Issue]:
    return governing_law_issue(GoverningLawReport.model_validate(data))
