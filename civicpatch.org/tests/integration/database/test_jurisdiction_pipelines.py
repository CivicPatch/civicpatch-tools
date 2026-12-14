"""Runs in flight by jurisdiction, against real Postgres.

The point is the queries: who has a run in flight (the outcome page asked for running) and the state
filter. Isolation: sentinel state 'zp'.
"""

import pytest
import pytest_asyncio

from database.database import get_pool
from database.jurisdiction_pipelines import get_run_facts
from database.pipeline_outcomes import get_outcome_page
from database.pipeline_runs import update_pipeline_run_status
from schemas.jurisdiction_pipelines import OutcomeFilter
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus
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


def _running_in(state: str) -> OutcomeFilter:
    return OutcomeFilter(
        state_code=state,
        name_query=None,
        jurisdiction_ocdid=None,
        outcomes=frozenset(),
        running=True,
        pipeline=None,
        issue_types=frozenset(),
        step=None,
    )


async def _finished_run(ocdid, kind, status=PipelineRunStatus.SUCCESS):
    run_id = await factories.start_run(ocdid, kind=kind)
    await update_pipeline_run_status(run_id, status.value)
    return run_id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_jurisdictions_with_a_run_in_flight_are_listed():
    await factories.start_run(_BUSY, kind=PEOPLE)
    await _finished_run(_IDLE, LAW)

    jurisdictions, total = await get_outcome_page(_running_in(_STATE), 1, 25)

    assert [j.jurisdiction_ocdid for j in jurisdictions] == [_BUSY]
    assert total == 1
    assert jurisdictions[0].jurisdiction_name == "Zp Busy"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_another_state_filter_lists_none_of_these():
    await factories.start_run(_BUSY, kind=PEOPLE)
    jurisdictions, _ = await get_outcome_page(_running_in("zq"), 1, 25)
    assert _BUSY not in [j.jurisdiction_ocdid for j in jurisdictions]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_facts_are_only_runs_in_flight():
    await _finished_run(_BUSY, LAW)
    await _finished_run(_BUSY, PEOPLE, PipelineRunStatus.ERROR)
    in_flight = await factories.start_run(_BUSY, kind=PEOPLE)

    facts = await get_run_facts([_BUSY])

    assert [f.pipeline_run_id for f in facts] == [in_flight]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_no_jurisdictions_asks_nothing():
    assert await get_run_facts([]) == []
