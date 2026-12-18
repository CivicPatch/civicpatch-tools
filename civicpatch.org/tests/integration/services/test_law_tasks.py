"""Constraint: sentinel state 'zz'; its state row, its two places and their runs are cleaned before and after each test."""

import pytest
import pytest_asyncio

import database.issues as issues_db
from core.law_tasks import LawTaskKind
from core.pipeline_run_issues.issue import QuoteMissIssue
from database.blocked_downloads import LAW_MISSES
from database.database import get_pool
from services.documents import get_blocked_downloads
from services.law_tasks import get_next_law_task
from shared.utils.run_reports import UnverifiedMark, UnverifiedMarksDetail
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_STATE = "ocd-jurisdiction/country:us/state:zz/government"
_FIRST = "ocd-jurisdiction/country:us/state:zz/place:zz_law_tasks_a/government"
_SECOND = "ocd-jurisdiction/country:us/state:zz/place:zz_law_tasks_b/government"
_PLACES = [_STATE, _FIRST, _SECOND]
_LAW = PipelineRunKind.GOVERNING_LAW_COLLECTOR


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (_PLACES,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (_PLACES,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_STATE, "zz", name="Zz State", level="state")
    await factories.seed_jurisdiction(_SECOND, "zz", name="Washington")
    await factories.seed_jurisdiction(_FIRST, "zz", name="Washington")
    yield
    await _wipe()


async def _missed(jurisdiction_ocdid: str, kind: PipelineRunKind = _LAW) -> None:
    run_id = await factories.start_run(jurisdiction_ocdid, kind=kind)
    await issues_db.upsert_issue(run_id, factories.source_blocked_issue())


async def test_places_with_one_name_come_in_ocdid_order_every_time():
    await _missed(_SECOND)
    await _missed(_FIRST)

    first_call, _ = await get_blocked_downloads("zz", LAW_MISSES, limit=10, offset=0)
    second_call, _ = await get_blocked_downloads("zz", LAW_MISSES, limit=10, offset=0)

    assert [download.jurisdiction_ocdid for download in first_call] == [_FIRST, _SECOND]
    assert second_call == first_call


async def test_law_misses_leave_out_a_roster_kept_from_its_host():
    await _missed(_FIRST, kind=PipelineRunKind.PEOPLE_COLLECTOR)

    assert await get_blocked_downloads("zz", LAW_MISSES, limit=10, offset=0) == ([], 0)


async def test_a_pending_quote_miss_reads_back():
    mark = UnverifiedMark(title="Title III", chapter="41", source_url="https://zz.example/41", quote="The mayor")
    run_id = await factories.start_run(_STATE, kind=_LAW)
    await issues_db.upsert_issue(run_id, QuoteMissIssue(data=UnverifiedMarksDetail(unverified_marks=[mark])))

    detail = await issues_db.get_pending_quote_miss(_STATE)

    assert detail is not None
    assert detail.unverified_marks == [mark]


async def test_a_state_with_no_statute_is_collect_statute_and_with_its_run_in_flight_a_wait():
    assert (await get_next_law_task("zz")).kind == LawTaskKind.COLLECT_STATUTE

    await factories.start_run(_STATE, kind=_LAW)

    assert (await get_next_law_task("ZZ")).kind == LawTaskKind.WAIT
