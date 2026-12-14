"""Each jurisdiction's three pipelines side by side, from its runs, outcomes and pending issues. Pure."""

from collections.abc import Sequence

from core.issue_weight import ISSUE_WEIGHT, UNKNOWN_ISSUE_WEIGHT
from schemas.jurisdiction_pipelines import (
    CellIssue,
    IssueFact,
    JurisdictionPipelines,
    JurisdictionRef,
    OutcomeFact,
    OutcomeFilter,
    PipelineOutcome,
    PipelineCell,
    RunFact,
)
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind

# The order the pipelines feed each other: the law, the organizations it sets up, the people in them.
PIPELINE_ORDER = (
    PipelineRunKind.GOVERNING_LAW_COLLECTOR,
    PipelineRunKind.ORGANIZATIONS_COLLECTOR,
    PipelineRunKind.PEOPLE_COLLECTOR,
)


def issue_cell_filter(
    *, state_code: str | None, name_query: str | None, outcomes: list[PipelineOutcome], running: bool
) -> OutcomeFilter | None:
    """The cells an issue list narrows to; None when nothing asks it to, so it stays whole."""
    if not outcomes and not running and not name_query:
        return None
    return OutcomeFilter(
        state_code=state_code,
        name_query=name_query,
        jurisdiction_ocdid=None,
        outcomes=frozenset(outcomes),
        running=running,
        pipeline=None,
        issue_types=frozenset(),
        step=None,
    )


def jurisdiction_pipelines(
    jurisdiction: JurisdictionRef,
    runs: Sequence[RunFact],
    outcomes: Sequence[OutcomeFact],
    issues: Sequence[IssueFact],
) -> JurisdictionPipelines:
    """`outcomes` holds one fact per pipeline for this jurisdiction: the outcome query answers every pair."""
    ocdid = jurisdiction.jurisdiction_ocdid
    cells: list[PipelineCell] = []
    for kind in PIPELINE_ORDER:
        own_runs = [run for run in runs if run.jurisdiction_ocdid == ocdid and run.kind == kind]
        outcome = next(fact for fact in outcomes if fact.jurisdiction_ocdid == ocdid and fact.kind == kind)
        own_issues = [issue for issue in issues if issue.jurisdiction_ocdid == ocdid and issue.kind == kind]
        cells.append(pipeline_cell(kind, own_runs, outcome, own_issues))
    return JurisdictionPipelines(
        jurisdiction_ocdid=ocdid,
        jurisdiction_name=jurisdiction.jurisdiction_name,
        state=jurisdiction.state,
        cells=cells,
    )


def pipeline_cell(
    kind: PipelineRunKind,
    runs: Sequence[RunFact],
    outcome: OutcomeFact,
    issues: Sequence[IssueFact],
) -> PipelineCell:
    """`runs` are one pipeline's runs in flight for one jurisdiction; the newest is the one shown."""
    latest = max(runs, key=lambda run: run.created_at) if runs else None
    return PipelineCell(
        kind=kind,
        pipeline_run_id=latest.pipeline_run_id if latest else None,
        status=latest.status if latest else None,
        progress=latest.progress if latest else None,
        started_at=latest.created_at if latest else None,
        outcome=outcome.outcome,
        latest_run_id=outcome.latest_run_id,
        latest_status=outcome.latest_status,
        latest_finished_at=outcome.latest_finished_at,
        issues=cell_issues(issues, outcome.latest_run_id),
    )


def cell_issues(issues: Sequence[IssueFact], latest_run_id: str | None) -> list[CellIssue]:
    """The latest run's issues first, then those still pending from earlier runs; each part heaviest first."""
    cell = [
        CellIssue(
            pipeline_run_id=issue.pipeline_run_id,
            issue_type=issue.issue_type,
            from_latest_run=issue.pipeline_run_id == latest_run_id,
        )
        for issue in issues
    ]
    return sorted(cell, key=lambda issue: (not issue.from_latest_run, -_weight(issue.issue_type), issue.issue_type))


def _weight(issue_type: str) -> int:
    if issue_type in IssueType:
        return ISSUE_WEIGHT[IssueType(issue_type)]
    return UNKNOWN_ISSUE_WEIGHT
