"""Integration tests for get_municipality_rows_for_state (municipalities list page, §8).

Real Postgres: name/officials_count/last_collected_at are plain SQL projections, but status
reuses the same has_people/is_fresh/has_url → classify_map_status path as
get_local_status_for_state (test_local_map_status.py) — this locks the row shape together
against real rows rather than re-proving the classification logic itself.

Run with: mise run tcp-integration
Isolation: sentinel state 'zz' + ocdid prefix 'zz-'; cleaned before/after each test.
"""

from tests.integration import factories
import datetime
import json
import uuid

import pytest
import pytest_asyncio

from database.coverage import get_municipality_rows_for_state
from database.database import get_pool

# Freshness is a rolling 90-day window, so fixtures are ages rather than fixed dates —
# absolute dates would silently age into the wrong bucket as the calendar moves.
_FRESH_SCRAPE = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "DELETE FROM memberships m USING posts p "
            "WHERE m.post_id = p.id AND p.jurisdiction_ocdid LIKE 'zz-%'"
        )
        for table in ("posts", "divisions", "organizations", "people"):
            await cur.execute(
                f"DELETE FROM {table} WHERE jurisdiction_ocdid LIKE 'zz-%'"
            )
        # `collect_and_publish` mints a run and a changeset per fresh fixture, and
        # `fk_changesets_jurisdiction_ocdid` is ON DELETE RESTRICT — without these the
        # jurisdiction delete below raises and the teardown silently leaves rows behind.
        for _table in ("changesets", "pipeline_runs"):
            await cur.execute(
                f"DELETE FROM {_table} WHERE jurisdiction_ocdid LIKE 'zz%'"
            )
        await cur.execute("DELETE FROM jurisdictions WHERE state = 'zz'")
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def clean_sentinels():
    await _wipe()
    yield
    await _wipe()


async def _insert_jurisdiction(
    ocdid, *, name, url=None, collected_at=None, level="local", parents=()
):
    data = json.dumps({k: v for k, v in {"name": name, "url": url}.items() if v})
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO jurisdictions
                (jurisdiction_ocdid, state, level, data, updated_at, status,
                 meta_parent_ocdids)
            VALUES (%s, 'zz', %s, %s, now(), 'active', %s)
            """,
            (ocdid, level, data, list(parents)),
        )
        await conn.commit()

    # Freshness is derived from published collection changesets now, not from a column a
    # fixture can set. `collected_at=None` means never collected, which is a real state.
    if collected_at is not None:
        await factories.collect_and_publish(ocdid, collected_at)
async def _add_people(ocdid, count):
    """Seated, not merely present: an officials count is a count of open memberships now."""
    division = ocdid.replace("ocd-jurisdiction", "ocd-division")
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO organizations (jurisdiction_ocdid, name) VALUES (%s, 'zz') "
            "RETURNING id",
            (ocdid,),
        )
        organization_id = (await cur.fetchone())[0]
        await cur.execute(
            "INSERT INTO divisions (ocdid, jurisdiction_ocdid) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING",
            (division, ocdid),
        )
        await cur.execute(
            "INSERT INTO posts (id, jurisdiction_ocdid, organization_id, role_id, division_ocdid) "
            "VALUES (post_id_of_key(%s, 'mayor', %s), %s, %s, 'mayor', %s) RETURNING id",
            (organization_id, division, ocdid, organization_id, division),
        )
        post_id = (await cur.fetchone())[0]
        for _ in range(count):
            await cur.execute(
                "INSERT INTO people (id, jurisdiction_ocdid, name, updated_at) "
                "VALUES (%s, %s, %s, now())",
                (person_id := str(uuid.uuid4()), ocdid, "x"),
            )
            await cur.execute(
                "INSERT INTO memberships "
                "(post_id, organization_id, person_id, opened_at) "
                "VALUES (%s, %s, %s, now())",
                (post_id, organization_id, person_id),
            )
        await conn.commit()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_row_shape_for_fresh_municipality():
    await _insert_jurisdiction(
        "zz-fresh", name="Fresh City", url="https://f", collected_at=_FRESH_SCRAPE
    )
    await _add_people("zz-fresh", 3)

    rows = await get_municipality_rows_for_state("zz")

    assert rows == [
        {
            "jurisdiction_ocdid": "zz-fresh",
            "name": "Fresh City",
            "status": "fresh",
            "officials_count": 3,
            "last_collected_at": _FRESH_SCRAPE.isoformat(),
            "counties": [],
        }
    ]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_untracked_municipality_has_no_last_collected_at():
    await _insert_jurisdiction("zz-untracked", name="Untracked Town", url=None, collected_at=None)

    rows = await get_municipality_rows_for_state("zz")

    assert rows == [
        {
            "jurisdiction_ocdid": "zz-untracked",
            "name": "Untracked Town",
            "status": "untracked",
            "officials_count": 0,
            "last_collected_at": None,
            "counties": [],
        }
    ]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_ordered_by_name():
    await _insert_jurisdiction("zz-b", name="Beta Town")
    await _insert_jurisdiction("zz-a", name="Alpha Town")

    rows = await get_municipality_rows_for_state("zz")

    assert [r["name"] for r in rows] == ["Alpha Town", "Beta Town"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_counties_come_from_county_parents_sorted_by_name():
    await _insert_jurisdiction("zz-x/county:west", name="West County", level="counties")
    await _insert_jurisdiction("zz-x/county:east", name="East County", level="counties")
    await _insert_jurisdiction(
        "zz-two-counties",
        name="Border Town",
        parents=["zz-x/county:west", "zz-x/county:east", "zz-school-district"],
    )
    await _insert_jurisdiction("zz-no-county", name="Lone Town")

    rows = {row["name"]: row for row in await get_municipality_rows_for_state("zz")}

    assert rows["Border Town"]["counties"] == [
        {"jurisdiction_ocdid": "zz-x/county:east", "name": "East County"},
        {"jurisdiction_ocdid": "zz-x/county:west", "name": "West County"},
    ]
    assert rows["Lone Town"]["counties"] == []
