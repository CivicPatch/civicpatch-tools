"""Pipeline 1's issues across runs, against real Postgres: only the newest run of a place that has reported keeps a
pending issue, whatever order the reports arrive in.

Isolation: sentinel state 'zz'; the two places' runs and the places are cleaned before and after each test.
"""

import pytest
import pytest_asyncio

import database.issues as issues_db
from core.pipeline_run_issues.issue import QuoteMissIssue, RosterMissIssue, SourceBlockedIssue
from database.database import get_pool
from database.blocked_downloads import get_pending_law_issue
from database.pipeline_runs import update_pipeline_run_status
from shared.utils.issue_types import IssueType
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl, UnverifiedMark, UnverifiedMarksDetail
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus
from tests.integration import factories

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_issues/government"
_OTHER = "ocd-jurisdiction/country:us/state:zz/place:zz_law_issues_other/government"
_DETAIL = MissDetail(
    missing=Missing.LAW, tried=[TriedUrl(url="https://zz.example/charter", reason=TriedReason.REFUSED)], skipped_urls=[]
)
_KIND = PipelineRunKind.GOVERNING_LAW_COLLECTOR


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", ([_OCDID, _OTHER],))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", ([_OCDID, _OTHER],))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    await factories.seed_jurisdiction(_OTHER, "zz")
    yield
    await _wipe()


async def _run(ocdid: str = _OCDID, kind: PipelineRunKind = _KIND) -> str:
    return await factories.start_run(ocdid, kind=kind)


async def _report(run_id: str, blocked: bool = True) -> None:
    await update_pipeline_run_status(run_id, PipelineRunStatus.SUCCESS.value)
    if blocked:
        await issues_db.upsert_issue(run_id, SourceBlockedIssue(data=_DETAIL))


async def _statuses(*run_ids: str) -> list[str | None]:
    pool = await get_pool()
    statuses = []
    async with pool.connection() as conn, conn.cursor() as cur:
        for run_id in run_ids:
            await cur.execute("SELECT status FROM pipeline_run_issues WHERE pipeline_run_id = %s::uuid", (run_id,))
            row = await cur.fetchone()
            statuses.append(row[0] if row else None)
    return statuses


async def test_a_second_failing_run_leaves_the_place_one_pending_issue():
    first, second = await _run(), await _run()
    await _report(first)
    await _report(second)

    assert await _statuses(first, second) == ["superseded", "pending"]


async def test_a_clean_run_leaves_the_place_no_pending_issue():
    failed, clean = await _run(), await _run()
    await _report(failed)
    await _report(clean, blocked=False)

    assert await _statuses(failed, clean) == ["superseded", None]


async def test_a_report_that_arrives_after_a_newer_run_finished_settles_its_own():
    older, newer = await _run(), await _run()
    await _report(newer, blocked=False)
    await _report(older)

    assert await _statuses(older) == ["superseded"]


async def test_a_newer_run_settles_an_earlier_runs_quote_miss():
    earlier, newer = await _run(), await _run()
    await update_pipeline_run_status(earlier, PipelineRunStatus.SUCCESS.value)
    mark = UnverifiedMark(title="Title III", chapter="41", source_url="https://zz.example/41", quote="The mayor")
    await issues_db.upsert_issue(earlier, QuoteMissIssue(data=UnverifiedMarksDetail(unverified_marks=[mark])))
    await _report(newer, blocked=False)

    assert await _statuses(earlier) == ["superseded"]


async def test_a_run_still_going_does_not_settle_the_issue_before_it():
    failed, going = await _run(), await _run()
    await _report(failed)

    assert await _statuses(failed, going) == ["pending", None]


async def test_another_places_and_another_pipelines_issues_are_left_alone():
    other_place = await _run(_OTHER)
    roster = await _run(kind=PipelineRunKind.PEOPLE_COLLECTOR)
    failed, clean = await _run(), await _run()
    await _report(other_place)
    await issues_db.upsert_issue(roster, RosterMissIssue(issue_type=IssueType.NO_ROSTER_FOUND, data=MissDetail(missing=Missing.ROSTER, tried=[], skipped_urls=[])))
    await _report(failed)
    await _report(clean, blocked=False)

    assert await _statuses(other_place, roster, failed) == ["pending", "pending", "superseded"]


async def test_the_places_pending_issue_reads_with_the_runs_in_a_row_that_failed():
    first, second = await _run(), await _run()
    await _report(first)
    await _report(second)

    issue = await get_pending_law_issue(_OCDID)

    assert issue is not None
    assert (issue.detail, issue.failing.runs) == (_DETAIL, 2)


async def test_a_place_a_clean_run_settled_and_another_places_issue_read_as_none():
    other_place, failed, clean = await _run(_OTHER), await _run(), await _run()
    await _report(other_place)
    await _report(failed)
    await _report(clean, blocked=False)

    assert await get_pending_law_issue(_OCDID) is None


async def test_an_issue_a_crashed_run_followed_reads_with_no_streak():
    failed, crashed = await _run(), await _run()
    await _report(failed)
    await update_pipeline_run_status(crashed, PipelineRunStatus.ERROR.value)

    issue = await get_pending_law_issue(_OCDID)

    assert issue is not None
    assert (issue.detail, issue.failing) == (_DETAIL, None)
