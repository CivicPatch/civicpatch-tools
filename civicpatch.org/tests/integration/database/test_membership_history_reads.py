"""The history reads behind the roster's date picker and the person page: every period, open and closed.

Isolation: sentinel state 'zz', cleaned before and after each test.
"""

import json
import uuid
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio

from database import divisions, membership_history, organizations, people
from database.database import get_pool
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_history_reads/government"
_BASE = "ocd-division/country:us/state:zz/place:zz_history_reads"

_PAGE = "https://zz-history-reads.gov/officers"
_TOOK_OFFICE = datetime(2026, 3, 1, 22, 30, tzinfo=timezone.utc)
_HANDOVER = datetime(2026, 5, 1, tzinfo=timezone.utc)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "DELETE FROM memberships m USING posts p WHERE m.post_id = p.id AND p.jurisdiction_ocdid = %s",
            (_OCDID,),
        )
        for table in ("posts", "divisions", "organizations", "people"):
            await cur.execute(f"DELETE FROM {table} WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def clean_sentinels():
    await _wipe()
    yield
    await _wipe()


async def _seed_succession() -> dict[str, str]:
    """One post, an outgoing mayor with a stated term and the one listed after them."""
    person_ids: dict[str, str] = {}
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO jurisdictions (jurisdiction_ocdid, state, level) VALUES (%s, 'zz', 'local')",
            (_OCDID,),
        )
        organization_id = await organizations.find_or_create(cur, _OCDID, "Officers")
        await divisions.find_or_create(cur, _BASE, _OCDID)
        post_id = await factories.seed_post(cur, _OCDID, organization_id, "mayor", _BASE)

        for name, opened_at, closed_at, start_date in (
            ("Outgoing", _TOOK_OFFICE, _HANDOVER, "2025-01-06"),
            ("Incoming", _HANDOVER, None, None),
        ):
            person_id = str(uuid.uuid4())
            person_ids[name] = person_id
            await cur.execute(
                "INSERT INTO people (id, jurisdiction_ocdid, name) VALUES (%s, %s, %s)",
                (person_id, _OCDID, name),
            )
            await cur.execute(
                """
                INSERT INTO memberships
                    (post_id, organization_id, person_id, opened_at, closed_at, start_date, sources)
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                """,
                (post_id, organization_id, person_id, opened_at, closed_at, start_date,
                 json.dumps([{"url": _PAGE, "note": "Mayor"}])),
            )
        await conn.commit()
    return person_ids


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_jurisdictions_history_holds_closed_and_open_periods_oldest_first():
    await _seed_succession()

    periods = await membership_history.get_for_jurisdiction(_OCDID)

    assert [(period.person_name, period.opened_on, period.closed_on) for period in periods] == [
        ("Outgoing", date(2026, 3, 1), date(2026, 5, 1)),
        ("Incoming", date(2026, 5, 1), None),
    ]
    assert periods[0].start_date == "2025-01-06"
    assert periods[0].organization_name == "Officers"
    assert periods[0].source_urls == [_PAGE]
    assert periods[0].post_label


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_history_and_the_past_roster_agree_on_the_day_someone_was_first_listed():
    """Opened late on 1 March: both reads count it as 1 March, so the picker and roster agree."""
    await _seed_succession()

    periods = await membership_history.get_for_jurisdiction(_OCDID)
    first_day = periods[0].opened_on

    roster = await membership_history.get_roster_on(_OCDID, first_day)

    assert [person["name"] for person in roster] == ["Outgoing"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_persons_history_is_only_theirs():
    person_ids = await _seed_succession()

    periods = await membership_history.get_for_person(person_ids["Outgoing"])

    assert [period.person_name for period in periods] == ["Outgoing"]
    assert periods[0].closed_on == date(2026, 5, 1)


async def _list_again(person_id: str, opened_at: datetime) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO memberships (post_id, organization_id, person_id, opened_at, sources)
            SELECT id, organization_id, %s, %s, '[]'::jsonb FROM posts WHERE jurisdiction_ocdid = %s
            """,
            (person_id, opened_at, _OCDID),
        )
        await conn.commit()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_a_persons_history_is_newest_first():
    person_ids = await _seed_succession()
    await _list_again(person_ids["Outgoing"], datetime(2026, 6, 1, tzinfo=timezone.utc))

    periods = await membership_history.get_for_person(person_ids["Outgoing"])

    assert [period.opened_on for period in periods] == [date(2026, 6, 1), date(2026, 3, 1)]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_roster_on_a_past_day_lists_who_was_listed_then_with_their_term():
    """The past roster is a whole roster: the person who left is on it, with their post and term."""
    await _seed_succession()

    roster = await membership_history.get_roster_on(_OCDID, date(2026, 4, 1))

    assert [person["name"] for person in roster] == ["Outgoing"]
    assert len(roster[0]["memberships"]) == 1
    assert roster[0]["start_date"] == "2025-01-06"
    assert roster[0]["division_ocdid"] == _BASE


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_roster_today_reads_the_same_with_or_without_a_date():
    await _seed_succession()

    on_today = await membership_history.get_roster_on(_OCDID, datetime.now(timezone.utc).date())
    current = await people.get_roster(jurisdiction_ocdid=_OCDID)

    assert on_today == current


@pytest.mark.asyncio
@pytest.mark.integration
async def test_the_roster_before_our_first_check_is_empty():
    await _seed_succession()

    assert await membership_history.get_roster_on(_OCDID, date(2026, 1, 1)) == []
