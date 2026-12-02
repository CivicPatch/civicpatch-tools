"""Runs by jurisdiction and the flow counts, against real Postgres.

The point is the queries: a lateral join for who has a run in flight, a DISTINCT ON for each
pipeline's last success, and the state filter on both. Isolation: sentinel state 'zp'.
"""

import pytest
import pytest_asyncio

from database.database import get_pool
from database.issues import upsert_issue
from database.jurisdiction_pipelines import get_jurisdictions_with_runs_in_flight, get_run_facts
from database.pipeline_flow import count_open_issues_by_kind, count_runs_in_flight_by_kind
from database.pipeline_runs import update_pipeline_run_status
from shared.utils.statuses import PipelineIssueType, PipelineRunKind, PipelineRunStatus
from tests.integration import factories

_STATE = "zp"
_BUSY = "ocd-jurisdiction/country:us/state:zp/place:zp_busy/government"
_IDLE = "ocd-jurisdiction/country:us/state:zp/place:zp_idle/government"
LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR
PEOPLE = PipelineRunKind.PEOPLE_COLLECTOR


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid in (_BUSY, _IDLE):
            await cur.execute(
                "DELETE FROM pipeline_run_issues WHERE pipeline_run_id IN ("
                "  SELECT id FROM pipeline_runs WHERE jurisdiction_ocdid = %s)",
                (ocdid,),
            )
            await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (ocdid,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_BUSY, _STATE, name="Zp Busy")
    await factories.seed_jurisdiction(_IDLE, _STATE, name="Zp Idle")
    yield
    await _wipe()


async def _finished_run(ocdid, kind, status=PipelineRunStatus.SUCCESS):
    run_id = await factories.start_run(ocdid, kind=kind)
    await update_pipeline_run_status(run_id, status.value)
    return run_id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_jurisdictions_with_a_run_in_flight_are_listed():
    await factories.start_run(_BUSY, kind=PEOPLE)
    await _finished_run(_IDLE, LAW)

    jurisdictions, total = await get_jurisdictions_with_runs_in_flight(_STATE, 1, 25)

    assert [j.jurisdiction_ocdid for j in jurisdictions] == [_BUSY]
    assert total == 1
    assert jurisdictions[0].jurisdiction_name == "Zp Busy"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_another_state_filter_lists_none_of_these():
    await factories.start_run(_BUSY, kind=PEOPLE)
    jurisdictions, _ = await get_jurisdictions_with_runs_in_flight("zq", 1, 25)
    assert _BUSY not in [j.jurisdiction_ocdid for j in jurisdictions]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_facts_are_runs_in_flight_and_each_pipelines_last_success():
    """An older success and a failure stay out: the cell shows what stands now."""
    await _finished_run(_BUSY, LAW)
    latest_law = await _finished_run(_BUSY, LAW)
    await _finished_run(_BUSY, PEOPLE, PipelineRunStatus.ERROR)
    in_flight = await factories.start_run(_BUSY, kind=PEOPLE)

    facts = await get_run_facts([_BUSY])

    assert sorted(f.pipeline_run_id for f in facts) == sorted([latest_law, in_flight])


@pytest.mark.integration
@pytest.mark.asyncio
async def test_no_jurisdictions_asks_nothing():
    assert await get_run_facts([]) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_flow_counts_runs_in_flight_and_open_issues_by_pipeline():
    await factories.start_run(_BUSY, kind=PEOPLE)
    await factories.start_run(_IDLE, kind=PEOPLE)
    failed = await _finished_run(_IDLE, LAW, PipelineRunStatus.ERROR)
    await upsert_issue(failed, PipelineIssueType.COST_CAP_REACHED, [{"spent_usd": "0.5000"}])

    running = await count_runs_in_flight_by_kind(_STATE)
    issues = await count_open_issues_by_kind(_STATE)

    assert running == {PEOPLE: 2}
    assert issues == {LAW: 1}
