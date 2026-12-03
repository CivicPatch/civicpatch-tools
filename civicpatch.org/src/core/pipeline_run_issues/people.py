"""Pipeline 3's issue, from its report. One at most: a capped run is already short and already says so."""

from typing import Any, Optional

from shared.utils.run_reports import NoDetail, PeopleRunReport
from .issue import CostCapIssue, Issue, ShortfallIssue


def people_issue(report: PeopleRunReport) -> Optional[Issue]:
    if report.stopped_at_cost_cap:
        return CostCapIssue(data=report.cost_cap or NoDetail())
    if report.shortfall is not None:
        return ShortfallIssue(data=report.shortfall)
    return None


def read(data: dict[str, Any]) -> Optional[Issue]:
    return people_issue(PeopleRunReport.model_validate(data))
