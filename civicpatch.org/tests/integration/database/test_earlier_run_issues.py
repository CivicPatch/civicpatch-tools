"""Invariant: every pipeline's issues across runs, against real Postgres: a place's newer run of a pipeline that
produced a result settles the issues its earlier runs left, through the two writes that record a result.

Isolation: sentinel state 'zz'; the place's runs and the place are cleaned before and after each test.
"""

import pytest
import pytest_asyncio

import database.issues as issues_db
from core.pipeline_run_issues.issue import PipelineErrorIssue
from database.database import get_pool
from database.pipeline_runs import update_pipeline_run_status
from shared.utils.run_reports import FailureDetail
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind, PipelineRunStatus
from tests.integration import factories

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_earlier_run_issues/government"
_ISSUE = PipelineErrorIssue(data=FailureDetail(error="boom"))


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM changesets WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    yield
    await _wipe()


async def _failed_run(kind: PipelineRunKind) -> str:
    run_id = await factories.start_run(_OCDID, kind=kind)
    await update_pipeline_run_status(run_id, PipelineRunStatus.ERROR.value)
    await issues_db.upsert_issue(run_id, _ISSUE)
    return run_id


async def _status_of(run_id: str) -> str:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT status FROM pipeline_run_issues WHERE pipeline_run_id = %s::uuid", (run_id,))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


@pytest.mark.parametrize("kind", list(PipelineRunKind))
async def test_a_newer_finished_run_settles_an_earlier_runs_issue(kind):
    earlier = await _failed_run(kind)
    newer = await factories.start_run(_OCDID, kind=kind)
    await update_pipeline_run_status(newer, PipelineRunStatus.SUCCESS.value)

    assert await _status_of(earlier) == PipelineIssueStatus.SUPERSEDED


@pytest.mark.parametrize("kind", list(PipelineRunKind))
async def test_a_failed_run_settles_nothing(kind):
    earlier = await _failed_run(kind)
    newer = await _failed_run(kind)

    assert (await _status_of(earlier), await _status_of(newer)) == (PipelineIssueStatus.PENDING, PipelineIssueStatus.PENDING)


async def test_a_cancelled_run_settles_nothing():
    earlier = await _failed_run(PipelineRunKind.ORGANIZATIONS_COLLECTOR)
    cancelled = await factories.start_run(_OCDID, kind=PipelineRunKind.ORGANIZATIONS_COLLECTOR)
    await update_pipeline_run_status(cancelled, PipelineRunStatus.CANCELLED.value)

    assert await _status_of(earlier) == PipelineIssueStatus.PENDING


async def test_a_run_still_going_settles_nothing():
    earlier = await _failed_run(PipelineRunKind.ORGANIZATIONS_COLLECTOR)
    going = await factories.start_run(_OCDID, kind=PipelineRunKind.ORGANIZATIONS_COLLECTOR)
    await update_pipeline_run_status(going, PipelineRunStatus.INIT.value)

    assert await _status_of(earlier) == PipelineIssueStatus.PENDING


async def test_an_issue_filed_mid_run_settles_nothing_until_its_run_finishes():
    earlier = await _failed_run(PipelineRunKind.PEOPLE_COLLECTOR)
    going = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    await issues_db.upsert_issue(going, _ISSUE)

    assert await _status_of(earlier) == PipelineIssueStatus.PENDING


async def test_an_issue_on_a_roster_waiting_for_review_outlives_a_newer_failed_run():
    reviewed = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    await factories.complete_run(reviewed)
    await issues_db.upsert_issue(reviewed, _ISSUE)
    await _failed_run(PipelineRunKind.PEOPLE_COLLECTOR)

    assert await _status_of(reviewed) == PipelineIssueStatus.PENDING


async def test_a_newer_roster_settles_the_issues_of_one_still_waiting_for_review():
    reviewed = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    await factories.complete_run(reviewed)
    await issues_db.upsert_issue(reviewed, _ISSUE)
    await factories.complete_run(await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR))

    assert await _status_of(reviewed) == PipelineIssueStatus.SUPERSEDED


async def test_an_issue_filed_at_ingest_stays_pending_for_the_publish_check_after_a_newer_run_succeeded():
    older = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    newer = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    await update_pipeline_run_status(newer, PipelineRunStatus.SUCCESS.value)
    await issues_db.upsert_issue(older, _ISSUE)

    assert await _status_of(older) == PipelineIssueStatus.PENDING


async def test_another_pipelines_newer_run_leaves_the_issue_alone():
    law = await _failed_run(PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    people = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    await update_pipeline_run_status(people, PipelineRunStatus.SUCCESS.value)

    assert await _status_of(law) == PipelineIssueStatus.PENDING
