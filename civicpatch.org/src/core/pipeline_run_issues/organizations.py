"""Pipeline 2's issue, from its report."""

from typing import Any, Optional

from shared.utils.run_reports import NoDetail, OrganizationsRunReport
from shared.utils.issue_types import IssueType
from .issue import CostCapIssue, Issue, NoDetailIssue


def organizations_issue(report: OrganizationsRunReport) -> Optional[Issue]:
    """No input hash means pipeline 2 had no law to read; the cap, that roles went unasked."""
    if report.input_hash is None:
        return NoDetailIssue(issue_type=IssueType.NO_GOVERNING_LAW)
    if report.stopped_at_cost_cap:
        return CostCapIssue(data=report.cost_cap or NoDetail())
    return None


def read(data: dict[str, Any]) -> Optional[Issue]:
    return organizations_issue(OrganizationsRunReport.model_validate(data))
