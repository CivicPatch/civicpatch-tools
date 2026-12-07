"""Law sources, changed one row at a time or saved a list at a time: each change touches only its own rows, keeps
their source, and is logged; a list is all or nothing, and found again by its url the next time."""

import asyncio
import json

import pytest
import pytest_asyncio
from psycopg.errors import CheckViolation

from database.database import get_pool
from schemas.law_source_lists import LawSourceList, ListEntry
from schemas.law_sources import LawSourceChange
from services.law_sources import (
    DuplicateLawSource,
    ListRefused,
    UnknownJurisdiction,
    UnknownLawSource,
    add_law_source,
    get_law_source_lists,
    get_law_sources,
    remove_law_source,
    save_law_source_list,
    update_law_source,
)
from shared.schemas import LawSourceKind

_STATE = "zz"
_CITY = "ocd-jurisdiction/country:us/state:zz/place:zylaw/government"
_CITY_TOWN = "ocd-jurisdiction/country:us/state:zz/place:zylaw_town/government"
_OTHER_CITY = "ocd-jurisdiction/country:us/state:zz/place:quorn/government"
_BREA = "ocd-jurisdiction/country:us/state:zz/place:brea/government"
_BREA_COUNTY = "ocd-jurisdiction/country:us/state:zz/county:brea/government"
_PLACES = (
    (_CITY, "Zylaw city", "local"),
    (_CITY_TOWN, "Zylaw town", "local"),
    (_OTHER_CITY, "Quorn city", "local"),
    (_BREA, "Brea city", "local"),
    (_BREA_COUNTY, "Brea County", "counties"),
)
_UNKNOWN = "ocd-jurisdiction/country:us/state:zz/place:zylaw_nowhere/government"
_USER_EMAIL = "law-sources-service@example.com"
_CHARTER = LawSourceChange(kind=LawSourceKind.CHARTER, url="https://zylaw.example/charter.pdf")
_CODE = LawSourceChange(kind=LawSourceKind.CODE, url="https://library.municode.example/zz/zylaw")
_LIST_URL = "https://library.municode.example/zz"
_CITY_CODE = _CODE.url
_OTHER_CITY_CODE = "https://library.municode.example/zz/quorn"


def _list(*entries: ListEntry) -> LawSourceList:
    return LawSourceList(state=_STATE, kind=LawSourceKind.CODE, listed_by="Municode", listed_by_url=_LIST_URL, entries=list(entries))


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid, _, _ in _PLACES:
            await cur.execute("DELETE FROM law_sources WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (ocdid,))
        await cur.execute("DELETE FROM users WHERE email = %s", (_USER_EMAIL,))
        await conn.commit()


async def _edits(ocdid: str) -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT count(*) FROM activity WHERE jurisdiction_ocdid = %s AND type = 'edit_jurisdiction'", (ocdid,))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


async def _insert(columns: dict) -> str:
    """A row written straight to the table, past the service: one the database must refuse."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        names = ", ".join(columns)
        await cur.execute(
            f"INSERT INTO law_sources (jurisdiction_ocdid, {names}) VALUES (%s, {', '.join(['%s'] * len(columns))}) RETURNING id::text",
            (_CITY, *columns.values()),
        )
        row = await cur.fetchone()
        await conn.commit()
    assert row is not None
    return row[0]


def _fields(rows) -> list[LawSourceChange]:
    return [LawSourceChange(kind=row.kind, url=row.url) for row in rows]


@pytest_asyncio.fixture(autouse=True)
async def _user_id():
    await _wipe()
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid, name, level in _PLACES:
            await cur.execute(
                "INSERT INTO jurisdictions (jurisdiction_ocdid, state, name, level, data, updated_at) "
                "VALUES (%s, %s, %s, %s, %s, now())",
                (ocdid, _STATE, name, level, json.dumps({"name": name})),
            )
        await cur.execute(
            "INSERT INTO users (email, provider, provider_user_id, username, role) "
            "VALUES (%s, 'test', %s, 'law-sources-service', 'maintainers') RETURNING id::text",
            (_USER_EMAIL, _USER_EMAIL),
        )
        row = await cur.fetchone()
        await conn.commit()
    assert row is not None
    yield row[0]
    await _wipe()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_none_known_until_one_is_added():
    assert await get_law_sources(_CITY) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_added_row_joins_the_others_records_its_person_and_is_logged(_user_id):
    await add_law_source(_CITY, _CHARTER, _user_id)
    await add_law_source(_CITY, _CODE, _user_id)

    rows = await get_law_sources(_CITY)
    assert _fields(rows) == [_CHARTER, _CODE]
    assert [(row.added_by_user_id, row.listed_by_url) for row in rows] == [(_user_id, None), (_user_id, None)]
    assert await _edits(_CITY) == 2


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_update_changes_only_its_row(_user_id):
    charter = await add_law_source(_CITY, _CHARTER, _user_id)
    await add_law_source(_CITY, _CODE, _user_id)
    rekinded = _CHARTER.model_copy(update={"kind": LawSourceKind.CHOSEN_FORM})

    await update_law_source(_CITY, charter.id, rekinded, _user_id)

    assert _fields(await get_law_sources(_CITY)) == [rekinded, _CODE]
    assert await _edits(_CITY) == 3


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_update_that_changes_nothing_logs_nothing(_user_id):
    charter = await add_law_source(_CITY, _CHARTER, _user_id)

    await update_law_source(_CITY, charter.id, _CHARTER, _user_id)

    assert await _edits(_CITY) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_removal_takes_only_its_row(_user_id):
    charter = await add_law_source(_CITY, _CHARTER, _user_id)
    await add_law_source(_CITY, _CODE, _user_id)

    await remove_law_source(_CITY, charter.id, _user_id)

    assert _fields(await get_law_sources(_CITY)) == [_CODE]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_two_adds_at_once_both_stay(_user_id):
    await asyncio.gather(add_law_source(_CITY, _CHARTER, _user_id), add_law_source(_CITY, _CODE, _user_id))

    assert sorted(row.kind for row in await get_law_sources(_CITY)) == [LawSourceKind.CHARTER, LawSourceKind.CODE]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_same_row_twice_is_refused(_user_id):
    await add_law_source(_CITY, _CODE, _user_id)

    with pytest.raises(DuplicateLawSource):
        await add_law_source(_CITY, _CODE, _user_id)
    assert await _edits(_CITY) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_another_places_row_is_unknown_here(_user_id):
    other = await add_law_source(_OTHER_CITY, _CODE, _user_id)

    with pytest.raises(UnknownLawSource):
        await remove_law_source(_CITY, other.id, _user_id)
    assert len(await get_law_sources(_OTHER_CITY)) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_id_that_is_not_a_uuid_is_unknown(_user_id):
    with pytest.raises(UnknownLawSource):
        await update_law_source(_CITY, "not-a-uuid", _CODE, _user_id)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_unknown_jurisdiction_is_refused(_user_id):
    with pytest.raises(UnknownJurisdiction):
        await add_law_source(_UNKNOWN, _CHARTER, _user_id)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_edit_of_a_lists_row_keeps_the_list_as_its_source(_user_id):
    saved = await save_law_source_list(_list(ListEntry(name="Zylaw city")), _user_id)

    await update_law_source(_CITY, saved.added[0].id, _CODE, _user_id)

    [row] = await get_law_sources(_CITY)
    assert (row.url, row.listed_by_url, row.added_by_user_id) == (_CODE.url, _LIST_URL, None)
    assert await _edits(_CITY) == 2


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["none", "both"])
async def test_a_row_needs_exactly_one_source(_user_id, source):
    columns = {"kind": "code", "url": _CODE.url}
    if source == "both":
        columns |= {"listed_by": "Municode directory", "listed_by_url": _LIST_URL, "added_by_user_id": _user_id}

    with pytest.raises(CheckViolation):
        await _insert(columns)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_name_with_two_places_refuses_the_list_and_saves_nothing(_user_id):
    with pytest.raises(ListRefused) as refused:
        await save_law_source_list(_list(ListEntry(name="Zylaw", url=_CITY_CODE), ListEntry(name="Quorn", url=_OTHER_CITY_CODE)), _user_id)

    assert refused.value.problems[0].jurisdiction_ocdids == [_CITY, _CITY_TOWN]
    assert await get_law_sources(_OTHER_CITY) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_list_sent_again_with_the_settled_ocdid_saves(_user_id):
    answer = await save_law_source_list(
        _list(ListEntry(name="Zylaw", url=_CITY_CODE, jurisdiction_ocdid=_CITY), ListEntry(name="Quorn", url=_OTHER_CITY_CODE)), _user_id
    )

    assert sorted(row.jurisdiction_ocdid for row in answer.added) == [_OTHER_CITY, _CITY]
    [row] = await get_law_sources(_CITY)
    assert (row.url, row.listed_by_url, row.added_by_user_id) == (_CITY_CODE, _LIST_URL, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_saving_a_list_again_updates_its_rows_and_adds_none(_user_id):
    await save_law_source_list(_list(ListEntry(name="Quorn", url=_OTHER_CITY_CODE)), _user_id)

    answer = await save_law_source_list(_list(ListEntry(name="Quorn", url=f"{_OTHER_CITY_CODE}/v2")), _user_id)

    assert [(change.before.url, change.after.url) for change in answer.changed] == [(_OTHER_CITY_CODE, f"{_OTHER_CITY_CODE}/v2")]
    assert [row.url for row in await get_law_sources(_OTHER_CITY)] == [f"{_OTHER_CITY_CODE}/v2"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_persons_row_survives_and_its_link_is_not_added_twice(_user_id):
    hand_other = await add_law_source(_OTHER_CITY, LawSourceChange(kind=LawSourceKind.CHARTER, url="https://quorn.example/charter"), _user_id)
    hand_same = await add_law_source(_OTHER_CITY, LawSourceChange(kind=LawSourceKind.CODE, url=_OTHER_CITY_CODE), _user_id)

    answer = await save_law_source_list(_list(ListEntry(name="Quorn", url=_OTHER_CITY_CODE)), _user_id)

    assert ([row.id for row in answer.already_present], answer.added) == ([hand_same.id], [])
    assert [row.id for row in await get_law_sources(_OTHER_CITY)] == [hand_other.id, hand_same.id]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_place_the_list_drops_is_named_and_keeps_its_row(_user_id):
    await save_law_source_list(_list(ListEntry(name="Quorn", url=_OTHER_CITY_CODE), ListEntry(name="Zylaw city", url=_CITY_CODE)), _user_id)

    answer = await save_law_source_list(_list(ListEntry(name="Quorn", url=_OTHER_CITY_CODE)), _user_id)

    assert ([row.jurisdiction_ocdid for row in answer.no_longer_listed], answer.unchanged_count) == ([_CITY], 1)
    assert len(await get_law_sources(_CITY)) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_states_saved_lists_come_back_with_their_counts(_user_id):
    await save_law_source_list(_list(ListEntry(name="Quorn", url=_OTHER_CITY_CODE), ListEntry(name="Zylaw city", url=_CITY_CODE)), _user_id)
    charters = LawSourceList(
        state=_STATE, kind=LawSourceKind.CHARTER, listed_by="Zz cities", listed_by_url="https://zz.example/charters", entries=[ListEntry(name="Quorn")]
    )
    await save_law_source_list(charters, _user_id)
    await add_law_source(_CITY, _CHARTER, _user_id)

    lists = await get_law_source_lists(_STATE)

    assert [(summary.listed_by, summary.kind, summary.row_count) for summary in lists] == [
        ("Municode", LawSourceKind.CODE, 2),
        ("Zz cities", LawSourceKind.CHARTER, 1),
    ]
    assert await get_law_source_lists("yy") == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_list_of_one_level_matches_a_name_there_only(_user_id):
    both = _list(ListEntry(name="Brea"))
    cities = both.model_copy(update={"level": "local"})

    with pytest.raises(ListRefused) as refused:
        await save_law_source_list(both, _user_id)
    saved = await save_law_source_list(cities, _user_id)

    assert refused.value.problems[0].jurisdiction_ocdids == [_BREA, _BREA_COUNTY]
    assert [row.jurisdiction_ocdid for row in saved.added] == [_BREA]
