"""What a governing_law_collector run is told: the place's name, its own laws, then its state's."""

import json

import pytest
import pytest_asyncio

import database.laws as laws_db
from database.database import get_pool
from database.users import SYSTEM_USER_ID
from services.governing_law import UnknownJurisdiction, collector_config
from shared.schemas import Law, LawKind

_UNKNOWN = "ocd-jurisdiction/country:us/state:vt/place:zylaw_nowhere/government"


_ZZ_TOWN = "ocd-jurisdiction/country:us/state:zz/place:zylaw_town/government"
_COUNTY = "ocd-jurisdiction/country:us/state:zz/county:zylaw/government"


@pytest_asyncio.fixture
async def zz_places():
    """A town and a county in the sentinel state 'zz'."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO jurisdictions (jurisdiction_ocdid, state, level, data, updated_at) VALUES "
            "(%s, 'zz', 'local', %s, now()), (%s, 'zz', 'counties', %s, now())",
            (_ZZ_TOWN, json.dumps({"name": "Zylaw town"}), _COUNTY, json.dumps({"name": "Zylaw County"})),
        )
        await conn.commit()
    yield
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", ([_ZZ_TOWN, _COUNTY],))
        await conn.commit()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_collector_is_told_its_places_name(zz_places):
    assert (await collector_config(_COUNTY)).name == "Zylaw County"


_ZZ_STATE = "ocd-jurisdiction/country:us/state:zz/government"
_ZZ_STATUTES = Law(kind=LawKind.STATUTE, url="https://zz.gov/statutes", name="ZZ Statutes")
_ZZ_TOWN_CHARTER = Law(kind=LawKind.CHARTER, url="https://zylaw.gov/charter")


@pytest_asyncio.fixture
async def zz_statutes(zz_places):
    """The state 'zz' with its statutes saved, and the town with its charter."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO jurisdictions (jurisdiction_ocdid, state, level, data, updated_at) VALUES (%s, 'zz', 'state', %s, now())",
            (_ZZ_STATE, json.dumps({"name": "Zedland"})),
        )
        await laws_db.insert_law(cur, _ZZ_STATE, _ZZ_STATUTES, SYSTEM_USER_ID)
        await laws_db.insert_law(cur, _ZZ_TOWN, _ZZ_TOWN_CHARTER, SYSTEM_USER_ID)
        await conn.commit()
    yield
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = ANY(%s)", ([_ZZ_STATE, _ZZ_TOWN],))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_ZZ_STATE,))
        await conn.commit()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_is_told_its_own_laws_then_its_states(zz_statutes):
    town = await collector_config(_ZZ_TOWN)
    state = await collector_config(_ZZ_STATE)

    assert [(law.kind, law.url) for law in town.laws] == [
        (LawKind.CHARTER, _ZZ_TOWN_CHARTER.url),
        (LawKind.STATUTE, _ZZ_STATUTES.url),
    ]
    # A state's own laws are its statutes; it isn't told them twice.
    assert [law.url for law in state.laws] == [_ZZ_STATUTES.url]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_unknown_jurisdiction_has_no_collector_config():
    with pytest.raises(UnknownJurisdiction):
        await collector_config(_UNKNOWN)
