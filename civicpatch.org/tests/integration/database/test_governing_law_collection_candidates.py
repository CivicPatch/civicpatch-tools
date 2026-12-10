"""Who is due for a collection: never read by pipeline 1 or last read over a year ago, never one in flight,
never a state; least recently tried first. Real Postgres: the run joins are SQL.

Isolation: sentinel state 'zz', cleaned before and after.
"""

import json

import pytest
import pytest_asyncio

from database.database import get_pool
from database.governing_law import get_collection_candidates
from database.pipeline_runs import has_unfinished_run
from database.pipeline_settings import set_cadence
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

_NEVER = "ocd-jurisdiction/country:us/state:zz/place:zz_never/government"
_STALE = "ocd-jurisdiction/country:us/state:zz/place:zz_stale/government"
_FRESH = "ocd-jurisdiction/country:us/state:zz/place:zz_fresh/government"
_STATE = "ocd-jurisdiction/country:us/state:zz/government"
_ALL = [_NEVER, _STALE, _FRESH, _STATE]


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await cur.execute("DELETE FROM pipeline_settings WHERE state = 'zz'")
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _seeded():
    await _wipe()
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid, level in [(_NEVER, "local"), (_STALE, "local"), (_FRESH, "local"), (_STATE, "state")]:
            await cur.execute(
                "INSERT INTO jurisdictions (jurisdiction_ocdid, state, level, data, updated_at) VALUES (%s, 'zz', %s, %s, now())",
                (ocdid, level, json.dumps({"name": ocdid})),
            )
        await conn.commit()
    await factories.collected_laws(_STALE, days_ago=400)
    await factories.collected_laws(_FRESH, days_ago=1)
    yield
    await _wipe()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_never_read_and_a_year_old_place_are_due_and_never_a_fresh_one_or_a_state():
    candidates = [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, None)]

    assert candidates == [_NEVER, _STALE]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_collection_in_flight_is_not_a_candidate_and_a_scrape_does_not_count():
    await factories.start_run(_NEVER, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await factories.start_run(_STALE)

    assert [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, None)] == [_STALE]
    assert await has_unfinished_run(_NEVER, PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    assert not await has_unfinished_run(_STALE, PipelineRunKind.GOVERNING_LAW_COLLECTOR)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_limit_is_kept():
    assert len(await get_collection_candidates("zz", 1, None)) == 1



@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_this_batch_tried_is_not_claimed_again_by_it_but_a_new_batch_may():
    run_id = await factories.start_run(_NEVER, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR, state_batch_id="batch-1")
    await factories.fail_run(run_id)

    assert [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, "batch-1")] == [_STALE]
    assert _NEVER in [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, "batch-2")]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_least_recently_tried_comes_first():
    run_id = await factories.start_run(_NEVER, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await factories.fail_run(run_id)
    await factories.backdate_run(run_id, 2)

    assert [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, None)] == [_STALE, _NEVER]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_run_that_failed_does_not_count_as_read():
    run_id = await factories.start_run(_NEVER, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await factories.fail_run(run_id)

    assert _NEVER in [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, None)]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_states_cadence_sets_how_old_a_read_may_get():
    # The read 400 days ago is due at the default year, and not under a cadence longer than its age.
    await set_cadence("zz", PipelineRunKind.GOVERNING_LAW_COLLECTOR, 5000, None, None)

    assert [c.jurisdiction_ocdid for c in await get_collection_candidates("zz", None, None)] == [_NEVER]
