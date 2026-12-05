"""Integration tests for the run calendar: which runs a day counts, per pipeline, and that the
day's list is the same runs. Isolation: sentinel state 'zx'."""

from datetime import UTC, datetime

import pytest
import pytest_asyncio

from core.calendar_range import day_range, month_range
from database.database import get_pool
from database.pipeline_run_summaries import get_run_calendar, get_run_day
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zx/place:zx_one/government"
_MONTH = "2031-03"

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_OCDID,))


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    yield
    await _wipe()


async def _run_at(when: datetime, kind: PipelineRunKind) -> str:
    run_id = await factories.start_run(_OCDID, kind=kind)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("UPDATE pipeline_runs SET created_at = %s WHERE id = %s", (when, run_id))
    return run_id


async def _runs_in_month() -> list[tuple[str, str, int]]:
    return [(str(d.day), d.kind, d.runs) for d in await get_run_calendar(month_range(_MONTH))]


async def test_a_day_counts_its_runs_per_pipeline():
    await factories.seed_jurisdiction(_OCDID, "zx")
    await _run_at(datetime(2031, 3, 3, 4, tzinfo=UTC), PipelineRunKind.PEOPLE_COLLECTOR)
    await _run_at(datetime(2031, 3, 3, 9, tzinfo=UTC), PipelineRunKind.PEOPLE_COLLECTOR)
    await _run_at(datetime(2031, 3, 3, 9, tzinfo=UTC), PipelineRunKind.GOVERNING_LAW_COLLECTOR)

    assert await _runs_in_month() == [
        ("2031-03-03", "governing_law_collector", 1),
        ("2031-03-03", "people_collector", 2),
    ]


async def test_a_run_counts_on_its_utc_day_and_not_outside_the_month():
    await factories.seed_jurisdiction(_OCDID, "zx")
    await _run_at(datetime(2031, 3, 31, 23, 59, tzinfo=UTC), PipelineRunKind.PEOPLE_COLLECTOR)
    await _run_at(datetime(2031, 4, 1, 0, 0, tzinfo=UTC), PipelineRunKind.PEOPLE_COLLECTOR)

    assert await _runs_in_month() == [("2031-03-31", "people_collector", 1)]


async def test_the_day_lists_the_runs_its_cell_counts_oldest_first():
    await factories.seed_jurisdiction(_OCDID, "zx")
    later = await _run_at(datetime(2031, 3, 3, 9, tzinfo=UTC), PipelineRunKind.PEOPLE_COLLECTOR)
    earlier = await _run_at(datetime(2031, 3, 3, 4, tzinfo=UTC), PipelineRunKind.ORGANIZATIONS_COLLECTOR)
    await factories.fail_run(earlier)

    page = await get_run_day(day_range(datetime(2031, 3, 3).date()), limit=50, offset=0)

    assert page.total == 2
    assert [row.pipeline_run_id for row in page.rows] == [earlier, later]
    assert page.rows[0].status == PipelineRunStatus.ERROR
    assert page.rows[0].finished_at is not None
    assert page.rows[1].finished_at is None
