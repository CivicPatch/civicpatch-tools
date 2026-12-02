"""Each jurisdiction's three pipelines side by side. Pure — runs in, cells out, no mocks."""

from datetime import datetime, timedelta, timezone

import pytest

from core.jurisdiction_pipelines import PIPELINE_ORDER, jurisdiction_pipelines
from schemas.jurisdiction_pipelines import JurisdictionRef, PipelineStage, RunFact
from shared.utils.statuses import PipelineRunKind

LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR
ORGANIZATIONS = PipelineRunKind.ORGANIZATIONS_COLLECTOR
PEOPLE = PipelineRunKind.PEOPLE_COLLECTOR
NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
HERE = JurisdictionRef(jurisdiction_ocdid="ocd-jurisdiction/here", jurisdiction_name="Here", state="vt")


def run(kind, *, run_id="r", finished=None, progress=0, started=NOW, ocdid=HERE.jurisdiction_ocdid):
    return RunFact(
        pipeline_run_id=run_id,
        jurisdiction_ocdid=ocdid,
        kind=kind,
        status="SUCCESS" if finished else "RUNNING",
        progress=progress,
        created_at=started,
        finished_at=finished,
    )


def stages(runs):
    return [cell.stage for cell in jurisdiction_pipelines(HERE, runs).cells]


@pytest.mark.unit
def test_cells_come_in_run_order():
    assert [cell.kind for cell in jurisdiction_pipelines(HERE, []).cells] == list(PIPELINE_ORDER)


@pytest.mark.unit
def test_nothing_run_reads_not_run():
    assert stages([]) == [PipelineStage.NOT_RUN] * 3


@pytest.mark.unit
def test_a_running_pipeline_carries_its_run():
    cells = jurisdiction_pipelines(HERE, [run(ORGANIZATIONS, run_id="r2", progress=40)]).cells
    assert cells[1].stage == PipelineStage.RUNNING
    assert (cells[1].pipeline_run_id, cells[1].progress) == ("r2", 40)


@pytest.mark.unit
def test_later_pipelines_wait_while_an_earlier_one_runs():
    """Brighton: the law is done, organizations are being read, so the people it would scrape for wait."""
    runs = [run(LAW, finished=NOW), run(ORGANIZATIONS)]
    assert stages(runs) == [PipelineStage.DONE, PipelineStage.RUNNING, PipelineStage.WAITING]


@pytest.mark.unit
def test_a_waiting_pipeline_keeps_its_last_done_date():
    done_at = NOW - timedelta(days=4)
    cells = jurisdiction_pipelines(HERE, [run(LAW), run(PEOPLE, finished=done_at)]).cells
    assert cells[2].stage == PipelineStage.WAITING
    assert cells[2].last_done_at == done_at


@pytest.mark.unit
def test_a_later_run_does_not_hold_an_earlier_pipeline():
    """Waiting flows down the chain only: people running says nothing about the law."""
    assert stages([run(LAW, finished=NOW), run(PEOPLE)]) == [
        PipelineStage.DONE,
        PipelineStage.NOT_RUN,
        PipelineStage.RUNNING,
    ]


@pytest.mark.unit
def test_the_newest_run_in_flight_is_the_one_shown():
    older = run(PEOPLE, run_id="old", progress=90, started=NOW - timedelta(hours=1))
    newer = run(PEOPLE, run_id="new", progress=5, started=NOW)
    assert jurisdiction_pipelines(HERE, [older, newer]).cells[2].pipeline_run_id == "new"


@pytest.mark.unit
def test_another_jurisdictions_runs_are_ignored():
    assert stages([run(LAW, ocdid="ocd-jurisdiction/elsewhere")]) == [PipelineStage.NOT_RUN] * 3
