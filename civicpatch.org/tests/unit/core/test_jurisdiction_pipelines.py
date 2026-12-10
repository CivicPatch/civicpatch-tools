"""Each jurisdiction's three pipelines side by side. Pure: runs, outcomes and issues in, cells out, no mocks."""

from datetime import datetime, timedelta, timezone

import pytest

from core.jurisdiction_pipelines import PIPELINE_ORDER, cell_issues, issue_cell_filter, jurisdiction_pipelines
from schemas.jurisdiction_pipelines import (
    IssueFact,
    JurisdictionRef,
    OutcomeFact,
    PipelineOutcome,
    RunFact,
)
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind

LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR
ORGANIZATIONS = PipelineRunKind.ORGANIZATIONS_COLLECTOR
PEOPLE = PipelineRunKind.PEOPLE_COLLECTOR
NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
HERE = JurisdictionRef(jurisdiction_ocdid="ocd-jurisdiction/here", jurisdiction_name="Here", state="vt")


def run(kind, *, run_id="r", progress=0, started=NOW, ocdid=HERE.jurisdiction_ocdid):
    return RunFact(
        pipeline_run_id=run_id,
        jurisdiction_ocdid=ocdid,
        kind=kind,
        status="RUNNING",
        progress=progress,
        created_at=started,
    )


def outcome(kind, value=PipelineOutcome.NOT_RUN, latest_run_id=None):
    return OutcomeFact(
        jurisdiction_ocdid=HERE.jurisdiction_ocdid,
        kind=kind,
        outcome=value,
        latest_run_id=latest_run_id,
        latest_status=None,
        latest_finished_at=None,
    )


def not_run():
    return [outcome(kind) for kind in PIPELINE_ORDER]


def pipelines(runs, outcomes=None, issues=()):
    return jurisdiction_pipelines(HERE, runs, outcomes or not_run(), issues)


def issue(issue_type, run_id, kind=PEOPLE):
    return IssueFact(jurisdiction_ocdid=HERE.jurisdiction_ocdid, kind=kind, pipeline_run_id=run_id, issue_type=issue_type)


def running_ids(runs):
    return [cell.pipeline_run_id for cell in pipelines(runs).cells]


@pytest.mark.unit
def test_cells_come_in_run_order():
    assert [cell.kind for cell in pipelines([]).cells] == list(PIPELINE_ORDER)


@pytest.mark.unit
def test_nothing_in_flight_carries_no_run():
    assert running_ids([]) == [None] * 3


@pytest.mark.unit
def test_a_running_pipeline_carries_its_run_and_only_it():
    cells = pipelines([run(ORGANIZATIONS, run_id="r2", progress=40)]).cells
    assert [cell.pipeline_run_id for cell in cells] == [None, "r2", None]
    assert cells[1].progress == 40


@pytest.mark.unit
def test_the_newest_run_in_flight_is_the_one_shown():
    older = run(PEOPLE, run_id="old", progress=90, started=NOW - timedelta(hours=1))
    newer = run(PEOPLE, run_id="new", progress=5, started=NOW)
    assert pipelines([older, newer]).cells[2].pipeline_run_id == "new"


@pytest.mark.unit
def test_another_jurisdictions_runs_are_ignored():
    assert running_ids([run(LAW, ocdid="ocd-jurisdiction/elsewhere")]) == [None] * 3


@pytest.mark.unit
def test_each_cell_carries_its_pipelines_outcome_and_latest_run():
    outcomes = [
        outcome(LAW, PipelineOutcome.FAILED, "law-run"),
        outcome(ORGANIZATIONS, PipelineOutcome.OK, "organizations-run"),
        outcome(PEOPLE),
    ]
    cells = pipelines([], outcomes).cells
    assert [(cell.outcome, cell.latest_run_id) for cell in cells] == [
        (PipelineOutcome.FAILED, "law-run"),
        (PipelineOutcome.OK, "organizations-run"),
        (PipelineOutcome.NOT_RUN, None),
    ]


@pytest.mark.unit
def test_a_running_pipeline_keeps_its_previous_outcome():
    outcomes = [outcome(LAW), outcome(ORGANIZATIONS), outcome(PEOPLE, PipelineOutcome.WARNING, "before")]
    cell = pipelines([run(PEOPLE, run_id="now")], outcomes).cells[2]
    assert (cell.outcome, cell.pipeline_run_id) == (PipelineOutcome.WARNING, "now")


@pytest.mark.unit
def test_issues_land_on_their_own_pipeline():
    outcomes = [outcome(LAW, PipelineOutcome.WARNING, "law-run"), outcome(ORGANIZATIONS), outcome(PEOPLE)]
    cells = pipelines([], outcomes, [issue(IssueType.SOURCE_BLOCKED, "law-run", kind=LAW)]).cells
    assert [len(cell.issues) for cell in cells] == [1, 0, 0]


@pytest.mark.unit
def test_the_latest_runs_issues_come_first_then_heaviest():
    issues = [
        issue(IssueType.FEWER_THAN_EXPECTED, "earlier"),
        issue(IssueType.PIPELINE_ERROR, "latest"),
        issue(IssueType.COST_CAP_REACHED, "latest"),
    ]
    ordered = cell_issues(issues, "latest")
    assert [(i.issue_type, i.from_latest_run) for i in ordered] == [
        (IssueType.COST_CAP_REACHED, True),
        (IssueType.PIPELINE_ERROR, True),
        (IssueType.FEWER_THAN_EXPECTED, False),
    ]


@pytest.mark.unit
def test_a_type_since_renamed_sorts_last_among_its_runs_issues():
    ordered = cell_issues([issue("retired_type", "latest"), issue(IssueType.PIPELINE_ERROR, "latest")], "latest")
    assert [i.issue_type for i in ordered] == [IssueType.PIPELINE_ERROR, "retired_type"]


@pytest.mark.unit
def test_with_no_finished_run_every_issue_is_from_an_earlier_run():
    assert cell_issues([issue(IssueType.PIPELINE_ERROR, "cancelled-before")], None)[0].from_latest_run is False


def for_issues(outcomes=(), *, running=False, name_query=None):
    return issue_cell_filter(state_code="wa", name_query=name_query, outcomes=list(outcomes), running=running)


@pytest.mark.unit
def test_an_issue_list_asked_for_no_outcome_stays_whole():
    assert for_issues() is None


@pytest.mark.unit
def test_an_outcome_pick_narrows_an_issue_list_by_outcome_alone():
    picked = for_issues([PipelineOutcome.FAILED])
    assert picked is not None
    assert (picked.outcomes, picked.running, picked.state_code) == ({PipelineOutcome.FAILED}, False, "wa")
    assert (picked.pipeline, picked.issue_types, picked.step) == (None, frozenset(), None)


@pytest.mark.unit
def test_running_or_a_name_alone_narrows_an_issue_list():
    assert for_issues(running=True) is not None
    assert for_issues(name_query="ced") is not None
