"""Laws, saved a place or a state at a time: each save sets its place's law of a kind, keeps a replaced law's
source, and is logged; one per kind per place, but parts beside their law."""

import asyncio
import json
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from psycopg.errors import CheckViolation, NotNullViolation, UniqueViolation

import database.laws as laws_db
from database.database import get_pool
from schemas.laws import LawSave
from services.laws import (
    SavedTwice,
    add_found_laws,
    UnknownJurisdiction,
    UnknownLaw,
    get_laws,
    get_laws_pane,
    get_state_laws,
    remove_law,
    save_laws,
    save_parts,
)
from database.users import SYSTEM_USER_ID
from shared.schemas import Law, LawKind, LawPartLink
from shared.utils.statuses import PipelineRunKind
from database.law_versions import record_law_versions_read
from tests.integration import factories
from tests.integration.factories import start_run

_STATE = "zz"
_CITY = "ocd-jurisdiction/country:us/state:zz/place:zylaw/government"
_OTHER_CITY = "ocd-jurisdiction/country:us/state:zz/place:quorn/government"
_PLACES = (
    (_CITY, "Zylaw city", "local"),
    (_OTHER_CITY, "Quorn city", "local"),
)
_UNKNOWN = "ocd-jurisdiction/country:us/state:zz/place:zylaw_nowhere/government"
_USER_EMAIL = "law-sources-service@example.com"
_CHARTER = LawSave(jurisdiction_ocdid=_CITY, kind=LawKind.CHARTER, url="https://zylaw.example/charter.pdf")
_CODE = LawSave(jurisdiction_ocdid=_CITY, kind=LawKind.CODE, url="https://library.municode.example/zz/zylaw")
_OTHER_CITY_CODE = LawSave(jurisdiction_ocdid=_OTHER_CITY, kind=LawKind.CODE, url="https://library.municode.example/zz/quorn")


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for ocdid, _, _ in _PLACES:
            await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = %s", (ocdid,))
            await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (ocdid,))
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
            f"INSERT INTO laws (jurisdiction_ocdid, {names}) VALUES (%s, {', '.join(['%s'] * len(columns))}) RETURNING id::text",
            (_CITY, *columns.values()),
        )
        row = await cur.fetchone()
        await conn.commit()
    assert row is not None
    return row[0]


def _fields(rows) -> list[tuple[LawKind, str]]:
    return [(row.kind, row.url) for row in rows]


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
async def test_none_known_until_one_is_saved():
    assert await get_laws(_CITY) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_saved_laws_record_their_person_and_each_is_logged(_user_id):
    answer = await save_laws([_CHARTER, _CODE], _user_id)

    rows = await get_laws(_CITY)
    assert sorted(_fields(rows)) == [(LawKind.CHARTER, _CHARTER.url), (LawKind.CODE, _CODE.url)]
    assert [row.added_by_user_id for row in rows] == [_user_id, _user_id]
    assert len(answer.added) == 2
    assert await _edits(_CITY) == 2


@pytest.mark.integration
@pytest.mark.asyncio
async def test_saving_a_kind_again_replaces_its_law_in_place(_user_id):
    [first] = (await save_laws([_CODE], _user_id)).added
    newer = _CODE.model_copy(update={"url": f"{_CODE.url}/v2", "name": "Zylaw Municipal Code"})

    answer = await save_laws([newer], _user_id)

    [row] = await get_laws(_CITY)
    assert (row.id, row.url, row.name) == (first.id, newer.url, "Zylaw Municipal Code")
    assert [(change.before.url, change.after.url) for change in answer.changed] == [(_CODE.url, newer.url)]
    assert await _edits(_CITY) == 2


@pytest.mark.integration
@pytest.mark.asyncio
async def test_saving_the_same_law_again_changes_and_logs_nothing(_user_id):
    await save_laws([_CODE], _user_id)

    answer = await save_laws([_CODE], _user_id)

    assert (answer.added, answer.changed, len(answer.unchanged)) == ([], [], 1)
    assert await _edits(_CITY) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_states_laws_are_saved_in_one_call_and_read_back_by_state(_user_id):
    await save_laws([_CODE, _OTHER_CITY_CODE], _user_id)

    laws = await get_state_laws(_STATE)

    assert sorted((law.jurisdiction_ocdid, law.url) for law in laws) == [(_OTHER_CITY, _OTHER_CITY_CODE.url), (_CITY, _CODE.url)]
    assert await get_state_laws("yy") == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_kind_twice_in_one_call_saves_nothing(_user_id):
    with pytest.raises(SavedTwice):
        await save_laws([_OTHER_CITY_CODE, _CODE, _CODE.model_copy(update={"url": f"{_CODE.url}/v2"})], _user_id)

    assert await get_laws(_OTHER_CITY) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_unknown_place_saves_nothing(_user_id):
    with pytest.raises(UnknownJurisdiction):
        await save_laws([_CODE, _CHARTER.model_copy(update={"jurisdiction_ocdid": _UNKNOWN})], _user_id)

    assert await get_laws(_CITY) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_two_saves_of_different_kinds_at_once_both_stay(_user_id):
    await asyncio.gather(save_laws([_CHARTER], _user_id), save_laws([_CODE], _user_id))

    assert sorted(row.kind for row in await get_laws(_CITY)) == [LawKind.CHARTER, LawKind.CODE]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_removal_takes_its_law_and_its_parts_only(_user_id):
    [charter, code] = (await save_laws([_CHARTER, _CODE], _user_id)).added
    await _insert({"kind": "code", "url": f"{_CODE.url}/title-1", "part_of_law_id": code.id, "added_by_user_id": _user_id})

    await remove_law(_CITY, code.id, _user_id)

    assert [row.id for row in await get_laws(_CITY)] == [charter.id]
    assert await _edits(_CITY) == 3


@pytest.mark.integration
@pytest.mark.asyncio
async def test_another_places_law_is_unknown_here(_user_id):
    [other] = (await save_laws([_OTHER_CITY_CODE], _user_id)).added

    with pytest.raises(UnknownLaw):
        await remove_law(_CITY, other.id, _user_id)
    assert len(await get_laws(_OTHER_CITY)) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_id_that_is_not_a_uuid_is_unknown(_user_id):
    with pytest.raises(UnknownLaw):
        await remove_law(_CITY, "not-a-uuid", _user_id)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_second_law_of_a_kind_is_refused_but_a_part_of_it_is_not(_user_id):
    [code] = (await save_laws([_CODE], _user_id)).added

    with pytest.raises(UniqueViolation):
        await _insert({"kind": "code", "url": f"{_CODE.url}/other", "added_by_user_id": _user_id})
    await _insert({"kind": "code", "url": f"{_CODE.url}/title-1", "part_of_law_id": code.id, "added_by_user_id": _user_id})

    # A place's laws are listed without their parts.
    assert [law.id for law in await get_laws(_CITY)] == [code.id]


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["none", "both"])
async def test_a_law_needs_exactly_one_source(_user_id, source):
    columns = {"kind": "code", "url": _CODE.url}
    if source == "both":
        columns |= {"added_by_user_id": _user_id, "pipeline_run_id": await start_run(_CITY)}

    with pytest.raises(CheckViolation):
        await _insert(columns)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_a_part_carries_the_form_of_government_mark(_user_id):
    code_id = await _insert({"kind": "code", "url": _CODE.url, "added_by_user_id": _user_id})
    part = {"kind": "code", "url": f"{_CODE.url}/title-1", "part_of_law_id": code_id, "added_by_user_id": _user_id}

    await _insert({**part, "form_of_government": True})
    with pytest.raises(CheckViolation):
        await _insert({"kind": "code", "url": f"{_CODE.url}/whole", "added_by_user_id": _user_id, "form_of_government": False})


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_law_needs_a_link(_user_id):
    with pytest.raises(NotNullViolation):
        await _insert({"kind": "code", "added_by_user_id": _user_id})


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_laws_parts_are_its_table_of_contents_as_the_newest_run_listed_it(_user_id):
    [code] = (await save_laws([_CODE], _user_id)).rows()
    run_id = await start_run(_CITY, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    later_run = await start_run(_CITY, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    animals, council, fees = (LawPartLink(url=f"{_CODE.url}/chapter-{n}", name=f"Chapter {n}") for n in (1, 2, 3))

    first = await save_parts(code.id, [animals, council], run_id)
    again = await save_parts(code.id, [fees, animals.model_copy(update={"name": "Chapter 1A. Animals"})], later_run)

    assert [(part.url, part.name, part.sort_order) for part in again] == [(fees.url, fees.name, 1), (animals.url, "Chapter 1A. Animals", 2)]
    assert again[1].id == first[0].id
    assert (first[0].part_of_law_id, first[0].kind, first[0].jurisdiction_ocdid, again[1].pipeline_run_id) == (code.id, LawKind.CODE, _CITY, run_id)
    assert [part.url for part in await laws_db.get_parts([code.id])] == [fees.url, animals.url]
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        dropped = await laws_db.get_part_by_url(cur, council.url)
    assert dropped is not None and dropped.sort_order is None
    assert await get_laws(_CITY) == [code]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_statutes_parts_from_its_zip_keep_their_marks_and_a_new_zip_replaces_them(_user_id):
    [code] = (await save_laws([_CODE], _user_id)).rows()
    first_upload = await start_run(_CITY, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    second_upload = await start_run(_CITY, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    towns, counties, elections = (LawPartLink(url=f"{_CODE.url}/chapter-{n}", name=f"Chapter {n}") for n in (1, 2, 3))

    await save_parts(code.id, [towns.model_copy(update={"form_of_government": True}), counties.model_copy(update={"form_of_government": True})], first_upload)
    again = await save_parts(code.id, [towns.model_copy(update={"form_of_government": False}), elections], second_upload)

    assert [(part.url, part.form_of_government) for part in await laws_db.get_parts([code.id])] == [(towns.url, False), (elections.url, None)]
    assert again[0].form_of_government is False


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_part_of_an_unknown_law_is_refused(_user_id):
    run_id = await start_run(_CITY, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    with pytest.raises(UnknownLaw):
        await save_parts("00000000-0000-0000-0000-000000000000", [], run_id)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_found_law_is_saved_by_the_system_only_where_its_place_has_none_of_its_kind(_user_id):
    await save_laws([_CHARTER], _user_id)
    found_charter = Law(kind=LawKind.CHARTER, url="https://ecode360.example/9", source_url=_CODE.url)
    found_code = Law(kind=LawKind.CODE, url=_CODE.url)

    added = await add_found_laws(_CITY, [found_charter, found_code])

    rows = await get_laws(_CITY)
    assert sorted(_fields(rows)) == [(LawKind.CHARTER, _CHARTER.url), (LawKind.CODE, _CODE.url)]
    assert [(law.kind, law.added_by_user_id) for law in added] == [(LawKind.CODE, SYSTEM_USER_ID)]
    assert await _edits(_CITY) == 2


# Constraint: its own sentinel state 'zl'; a state row in 'zz' would race the other tests that seed one.
_ZL_STATE = "ocd-jurisdiction/country:us/state:zl/government"
_ZL_TOWN = "ocd-jurisdiction/country:us/state:zl/place:zylaw/government"


async def _wipe_zl():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        places = [_ZL_STATE, _ZL_TOWN]
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await conn.commit()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_places_pane_shows_its_states_statute_as_the_states_run_read_it(_user_id):
    await _wipe_zl()
    try:
        await factories.seed_jurisdiction(_ZL_STATE, "zl", "Zedland", "state")
        await factories.seed_jurisdiction(_ZL_TOWN, "zl", "Zylaw town")
        charter = LawSave(jurisdiction_ocdid=_ZL_TOWN, kind=LawKind.CHARTER, url="https://zylaw.example/charter.pdf")
        statute = LawSave(jurisdiction_ocdid=_ZL_STATE, kind=LawKind.STATUTE, url="https://zl.gov/statutes")
        [charter_row, statute_row] = (await save_laws([charter, statute], _user_id)).rows()
        state_run = await start_run(_ZL_STATE, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
        version = await factories.law_version(statute_row.id, state_run, datetime(2026, 12, 14, tzinfo=timezone.utc))
        await record_law_versions_read(state_run, [version])

        pane = await get_laws_pane(_ZL_TOWN)
        state_pane = await get_laws_pane(_ZL_STATE)
    finally:
        await _wipe_zl()

    assert [law.url for law in pane.state_laws] == [statute.url]
    assert [(read.law_id, read.last_read_at is not None) for read in pane.law_reads] == [(charter_row.id, False), (statute_row.id, True)]
    assert state_pane.state_laws == []
    assert [read.law_id for read in state_pane.law_reads] == [statute_row.id]
