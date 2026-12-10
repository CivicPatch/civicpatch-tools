"""The flow over a state, whole, against real Postgres; runs and issues written only through the app's own paths.

Isolation: sentinel states 'zp' (asked for) and 'zq' (must not count).
"""

import pytest
import pytest_asyncio

from database.database import get_pool
from database.issues import upsert_issue
from database.pipeline_runs import update_pipeline_run_status
from schemas.jurisdiction_pipelines import PipelineFlow, PipelineOutcome
from services.pipeline_flow import get_pipeline_flow
from shared.utils.pipeline_steps import PeopleCollectorStep
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus
from tests.integration import factories

_STATE = "zp"
_OTHER_STATE = "zq"
LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR
ORGANIZATIONS = PipelineRunKind.ORGANIZATIONS_COLLECTOR
PEOPLE = PipelineRunKind.PEOPLE_COLLECTOR


def _ocdid(state: str, slug: str) -> str:
    return f"ocd-jurisdiction/country:us/state:{state}/place:{slug}/government"


ASH = _ocdid(_STATE, "ash")
BEECH = _ocdid(_STATE, "beech")
CYPRESS = _ocdid(_STATE, "cypress")
DATE = _ocdid(_OTHER_STATE, "date")
_ALL = (ASH, BEECH, CYPRESS, DATE)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid in _ALL:
            await cur.execute(
                "DELETE FROM pipeline_run_issues WHERE pipeline_run_id IN ("
                "  SELECT id FROM pipeline_runs WHERE jurisdiction_ocdid = %s)",
                (ocdid,),
            )
            await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM pipeline_outcomes WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (ocdid,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    for ocdid, state in ((ASH, _STATE), (BEECH, _STATE), (CYPRESS, _STATE), (DATE, _OTHER_STATE)):
        await factories.seed_jurisdiction(ocdid, state)
    yield
    await _wipe()


async def _finished(ocdid: str, kind: PipelineRunKind, status: PipelineRunStatus) -> str:
    run_id = await factories.start_run(ocdid, kind=kind)
    await update_pipeline_run_status(run_id, status.value)
    return run_id


def _readable(flow: PipelineFlow) -> dict:
    """Outcome counts by name and only the steps holding a run, so the assertion reads as the seed does."""
    steps = {}
    for step in flow.steps:
        outcomes = {count.outcome: count.count for count in step.outcomes}
        busy = {count.step: count.count for count in step.running_steps if count.count}
        steps[step.kind] = (step.running, outcomes, busy)
    return {"steps": steps, "never_run": flow.never_run}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_flow_of_a_state_counts_each_pipelines_outcomes_runs_and_never_run():
    await _finished(ASH, LAW, PipelineRunStatus.ERROR)
    warned = await _finished(ASH, ORGANIZATIONS, PipelineRunStatus.SUCCESS)
    await upsert_issue(warned, factories.cost_cap_issue())
    await factories.start_run(ASH, kind=PEOPLE, status=PeopleCollectorStep.CRAWL_PAGE)
    await _finished(BEECH, LAW, PipelineRunStatus.SUCCESS)
    await _finished(BEECH, PEOPLE, PipelineRunStatus.SUCCESS)
    await _finished(DATE, LAW, PipelineRunStatus.ERROR)

    assert _readable(await get_pipeline_flow(_STATE)) == {
        "steps": {
            LAW: (0, {PipelineOutcome.FAILED: 1, PipelineOutcome.OK: 1}, {}),
            ORGANIZATIONS: (0, {PipelineOutcome.WARNING: 1, PipelineOutcome.NOT_RUN: 1}, {}),
            PEOPLE: (1, {PipelineOutcome.NOT_RUN: 1, PipelineOutcome.OK: 1}, {PeopleCollectorStep.CRAWL_PAGE: 1}),
        },
        "never_run": 1,
    }
