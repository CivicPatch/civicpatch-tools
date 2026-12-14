"""`pipeline_outcomes` follows every write path, against real Postgres. The rule itself is test_pipeline_outcomes.py's.

Isolation: sentinel state 'zr'.
"""

import asyncio
from datetime import timedelta

import pytest
import pytest_asyncio

from database.database import get_pool
from database.issues import resolve_issue, resolve_issues, upsert_issue
from database.pipeline_outcome_refresh import rebuild_pipeline_outcomes, refresh_pipeline_outcomes
from database.pipeline_runs import expire_stale_pipeline_runs, update_pipeline_run_status
from schemas.jurisdiction_pipelines import PipelineOutcome
from shared.utils.issue_types import IssueType
from shared.utils.pipeline_steps import PeopleCollectorStep
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus
from tests.integration import factories

_STATE = "zr"
LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR
PEOPLE = PipelineRunKind.PEOPLE_COLLECTOR
ELM = "ocd-jurisdiction/country:us/state:zr/place:elm/government"
# Far enough back that no other test's in-flight run is old enough for the sweep these tests call.
_ANCIENT = timedelta(days=3650)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "DELETE FROM pipeline_run_issues WHERE pipeline_run_id IN ("
            "  SELECT id FROM pipeline_runs WHERE jurisdiction_ocdid = %s)",
            (ELM,),
        )
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ELM,))
        await cur.execute("DELETE FROM pipeline_outcomes WHERE jurisdiction_ocdid = %s", (ELM,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (ELM,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(ELM, _STATE)
    yield
    await _wipe()


async def _row(kind: PipelineRunKind) -> tuple | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT outcome, issue_types, latest_run_id::text, running_step FROM pipeline_outcomes"
            " WHERE jurisdiction_ocdid = %s AND kind = %s",
            (ELM, kind),
        )
        return await cur.fetchone()


async def _issue_ids_of(run_id: str) -> list[str]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT id::text FROM pipeline_run_issues WHERE pipeline_run_id = %s", (run_id,))
        return [row[0] for row in await cur.fetchall()]


async def _warned_run(kind: PipelineRunKind) -> str:
    run_id = await factories.start_run(ELM, kind=kind)
    await update_pipeline_run_status(run_id, PipelineRunStatus.SUCCESS.value)
    await upsert_issue(run_id, factories.cost_cap_issue())
    return run_id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_started_run_is_in_flight_and_its_report_moves_the_step():
    run_id = await factories.start_run(ELM, kind=PEOPLE, status=PeopleCollectorStep.CRAWL_PAGE)
    assert await _row(PEOPLE) == (PipelineOutcome.NOT_RUN, [], None, PeopleCollectorStep.CRAWL_PAGE)
    await update_pipeline_run_status(run_id, PipelineRunStatus.SUCCESS.value)
    assert await _row(PEOPLE) == (PipelineOutcome.OK, [], run_id, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_resolving_the_issue_clears_the_warning():
    run_id = await _warned_run(LAW)
    assert (await _row(LAW))[0] == PipelineOutcome.WARNING
    await resolve_issue((await _issue_ids_of(run_id))[0])
    assert (await _row(LAW))[0] == PipelineOutcome.OK


@pytest.mark.integration
@pytest.mark.asyncio
async def test_resolving_a_page_of_issues_clears_the_warning():
    run_id = await _warned_run(LAW)
    assert await resolve_issues(await _issue_ids_of(run_id)) == 1
    assert (await _row(LAW))[0] == PipelineOutcome.OK


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_newer_run_superseding_the_issue_clears_the_warning():
    await _warned_run(PEOPLE)
    newer = await factories.start_run(ELM, kind=PEOPLE)
    await update_pipeline_run_status(newer, PipelineRunStatus.SUCCESS.value)
    assert (await _row(PEOPLE))[0] == PipelineOutcome.OK


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_run_the_sweep_expires_fails():
    run_id = await factories.start_run(ELM, kind=LAW)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE pipeline_runs SET updated_at = now() - %s::interval - interval '1 day' WHERE id = %s",
            (_ANCIENT, run_id),
        )
        await conn.commit()
    await expire_stale_pipeline_runs(_ANCIENT)
    assert await _row(LAW) == (PipelineOutcome.FAILED, [], run_id, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_two_issues_filed_at_once_both_show():
    run_id = await factories.start_run(ELM, kind=LAW)
    await update_pipeline_run_status(run_id, PipelineRunStatus.SUCCESS.value)
    await asyncio.gather(
        upsert_issue(run_id, factories.cost_cap_issue()),
        upsert_issue(run_id, factories.source_blocked_issue()),
    )
    assert (await _row(LAW))[1] == sorted([IssueType.COST_CAP_REACHED, IssueType.SOURCE_BLOCKED])


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_repeated_refresh_changes_nothing():
    run_id = await _warned_run(LAW)
    before = await _row(LAW)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await refresh_pipeline_outcomes(cur, [run_id, run_id])
        await conn.commit()
    assert await _row(LAW) == before


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_rebuild_recreates_what_the_writes_left():
    await _warned_run(LAW)
    await factories.start_run(ELM, kind=PEOPLE, status=PeopleCollectorStep.CRAWL_PAGE)
    before = (await _row(LAW), await _row(PEOPLE))
    pool = await get_pool()
    # Rolled back: the rebuild empties the whole table, which other tests share.
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_outcomes WHERE jurisdiction_ocdid = %s", (ELM,))
        await rebuild_pipeline_outcomes(cur)
        await cur.execute(
            "SELECT kind, outcome, issue_types, latest_run_id::text, running_step FROM pipeline_outcomes"
            " WHERE jurisdiction_ocdid = %s",
            (ELM,),
        )
        rebuilt = {row[0]: tuple(row[1:]) for row in await cur.fetchall()}
        await conn.rollback()
    assert (rebuilt[LAW], rebuilt[PEOPLE]) == before


@pytest.mark.integration
@pytest.mark.asyncio
async def test_deleting_the_runs_takes_their_rows():
    await _warned_run(LAW)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "DELETE FROM pipeline_run_issues WHERE pipeline_run_id IN ("
            "  SELECT id FROM pipeline_runs WHERE jurisdiction_ocdid = %s)",
            (ELM,),
        )
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ELM,))
        await conn.commit()
    assert await _row(LAW) is None
