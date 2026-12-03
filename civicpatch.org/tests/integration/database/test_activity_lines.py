"""Integration test for get_activity_lines: one line per run, per changeset, or per lone row.

Real Postgres, because the grouping and the paging are the SQL itself.

Run with: mise run tcp-integration
Isolation: a sentinel user and jurisdiction, deleted before and after; the sentinel user is every
seeded row's author, so filtering to them keeps the rest of the table out of the assertions.
"""

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio

from database.activity_lines import count_activity_lines, get_activity_lines
from database.database import get_pool
from schemas.activity import ActivityLineSource, ActivityWho
from shared.utils.statuses import ActivityType

_EMAIL = "zz-activity-lines@example.com"
_OCDID = "ocd-jurisdiction/country:us/state:zz/place:activity_lines/government"
_CHANGESET = "00000000-0000-4000-8000-0000000a1100"
_T0 = datetime(2026, 11, 23, 16, 0, tzinfo=UTC)

_ALL_TYPES = [
    ActivityType.PUBLISH_REVIEW,
    ActivityType.ADD_PERSON,
    ActivityType.EDIT_PERSON,
    ActivityType.EDIT_JURISDICTION,
]


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM users WHERE email = %s", (_EMAIL,))


async def _seed() -> str:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO users (email, provider, provider_user_id, username, role) "
            "VALUES (%s, 'email', %s, 'zz-activity-lines', 'maintainers') RETURNING id::text",
            (_EMAIL, _EMAIL),
        )
        row = await cur.fetchone()
        assert row is not None
        user_id = row[0]
        # Two overlapping runs on one place: each must stay its own line.
        for minutes in (0, 2):
            await cur.execute(
                "INSERT INTO pipeline_runs (id, jurisdiction_ocdid, kind, status, created_at, finished_at, "
                "created_by_user_id) VALUES (gen_random_uuid(), %s, 'people_collector', 'completed', %s, %s, %s)",
                (_OCDID, _T0 + timedelta(minutes=minutes), _T0 + timedelta(minutes=minutes + 10), user_id),
            )
        # A publish and the three people it changed share one changeset.
        for activity_type, minutes in (
            (ActivityType.ADD_PERSON, 30),
            (ActivityType.EDIT_PERSON, 30),
            (ActivityType.ADD_PERSON, 30),
            (ActivityType.PUBLISH_REVIEW, 31),
        ):
            await cur.execute(
                "INSERT INTO activity (type, jurisdiction_ocdid, changeset_id, user_id, created_at) "
                "VALUES (%s, %s, %s, %s, %s)",
                (activity_type, _OCDID, _CHANGESET, user_id, _T0 + timedelta(minutes=minutes)),
            )
        # A lone edit with no changeset, and a run start the run's own line stands for.
        for activity_type, minutes in ((ActivityType.EDIT_JURISDICTION, 40), (ActivityType.PIPELINE_RUN_START, 0)):
            await cur.execute(
                "INSERT INTO activity (type, jurisdiction_ocdid, user_id, created_at) VALUES (%s, %s, %s, %s)",
                (activity_type, _OCDID, user_id, _T0 + timedelta(minutes=minutes)),
            )
    return user_id


@pytest_asyncio.fixture
async def seeded_user():
    await _wipe()
    yield await _seed()
    await _wipe()


def _ours(page, user_id: str):
    """The seeded lines only: every other row in the table belongs to someone else."""
    run_ids = {run.id for run in page.runs if run.jurisdiction_ocdid == _OCDID}
    entry_lines = {entry.changeset_id or entry.id for entry in page.entries if entry.jurisdiction_ocdid == _OCDID}
    return [key for key in page.keys if key.line_id in run_ids | entry_lines]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_run_a_publish_and_a_lone_edit_are_one_line_each(seeded_user):
    page = await get_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=True, limit=1000, offset=0)
    ours = _ours(page, seeded_user)

    sources = sorted(key.source for key in ours)
    assert sources == [ActivityLineSource.ACTIVITY, ActivityLineSource.ACTIVITY, ActivityLineSource.RUN, ActivityLineSource.RUN]
    publish = [entry for entry in page.entries if entry.changeset_id == _CHANGESET]
    assert len(publish) == 4


@pytest.mark.asyncio
@pytest.mark.integration
async def test_run_start_and_end_rows_never_appear(seeded_user):
    page = await get_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=True, limit=1000, offset=0)

    assert all(entry.type != ActivityType.PIPELINE_RUN_START for entry in page.entries)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_page_boundary_never_splits_a_publish(seeded_user):
    """A page of one line, holding the publish, holds all four of its rows."""
    every = await get_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=True, limit=1000, offset=0)
    position = [key.line_id for key in every.keys].index(_CHANGESET)

    page = await get_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=True, limit=1, offset=position)

    assert [key.line_id for key in page.keys] == [_CHANGESET]
    assert len(page.entries) == 4


@pytest.mark.asyncio
@pytest.mark.integration
async def test_runs_drop_out_when_scrapes_are_not_asked_for(seeded_user):
    page = await get_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=False, limit=1000, offset=0)

    assert not [run for run in page.runs if run.jurisdiction_ocdid == _OCDID and run.changeset_id is None]
    assert all(key.source == ActivityLineSource.ACTIVITY for key in page.keys)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_system_shows_none_of_a_persons_lines(seeded_user):
    page = await get_activity_lines(ActivityWho.SYSTEM, _ALL_TYPES, include_runs=True, limit=1000, offset=0)

    assert not _ours(page, seeded_user)


_DEFAULT_EMAIL = "zz-activity-lines-default@example.com"


@pytest_asyncio.fixture
async def default_role_edit(seeded_user):
    """A lone edit by a default-role person, beside the maintainer's lines."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM users WHERE email = %s", (_DEFAULT_EMAIL,))
        await cur.execute(
            "INSERT INTO users (email, provider, provider_user_id, username, role) "
            "VALUES (%s, 'email', %s, 'zz-activity-lines-default', 'default') RETURNING id::text",
            (_DEFAULT_EMAIL, _DEFAULT_EMAIL),
        )
        row = await cur.fetchone()
        assert row is not None
        await cur.execute(
            "INSERT INTO activity (type, jurisdiction_ocdid, user_id, created_at) "
            "VALUES ('edit_person', %s, %s, %s) RETURNING id::text",
            (_OCDID, row[0], _T0 + timedelta(minutes=50)),
        )
        edit = await cur.fetchone()
        assert edit is not None
    yield edit[0]
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM users WHERE email = %s", (_DEFAULT_EMAIL,))


async def _line_ids(who: ActivityWho) -> set[str]:
    page = await get_activity_lines(who, _ALL_TYPES, include_runs=True, limit=1000, offset=0)
    return {key.line_id for key in page.keys}


@pytest.mark.asyncio
@pytest.mark.integration
async def test_everyone_holds_every_authors_lines(default_role_edit):
    ids = await _line_ids(ActivityWho.EVERYONE)

    assert default_role_edit in ids
    assert _CHANGESET in ids


@pytest.mark.asyncio
@pytest.mark.integration
async def test_quarantined_holds_only_default_role_lines(default_role_edit):
    ids = await _line_ids(ActivityWho.QUARANTINED)

    assert default_role_edit in ids
    assert _CHANGESET not in ids


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_count_is_the_pages_total(seeded_user):
    page = await get_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=True, limit=1, offset=0)

    assert await count_activity_lines(ActivityWho.PEOPLE, _ALL_TYPES, include_runs=True) == page.total
