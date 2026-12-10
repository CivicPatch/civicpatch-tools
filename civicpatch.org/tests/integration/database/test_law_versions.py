"""`law_versions` against real Postgres: one row per distinct text of a law, a re-read of the same text checked
again, the last checked found within a window, and the newest of each law pipeline 2 reads.

Isolation: sentinel state 'zz' and a sentinel blob bucket, cleaned before and after each test.
"""

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

from database.blobs import insert_blob
from database.database import get_pool
import database.laws as laws_db
from database.law_versions import (
    get_checked_law_version,
    get_law_version,
    get_newest_law_versions,
    insert_law_version,
    touch_law_version,
)
from database.users import SYSTEM_USER_ID
from shared.schemas import Law, LawKind, SavedLaw
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_pages/government"
_URL = "https://legislature.vermont.gov/statutes/section/24/039/01304"
_STATE_OCDID = "ocd-jurisdiction/country:us/state:zz/government"
_OTHER_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_pages_other/government"
_ALL = [_OCDID, _STATE_OCDID, _OTHER_OCDID]
_BUCKET = "zz-law-versions"
_JANUARY = datetime(2026, 1, 1, tzinfo=timezone.utc)
_JUNE = datetime(2026, 6, 1, tzinfo=timezone.utc)


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await cur.execute("DELETE FROM blobs WHERE bucket = ANY(%s)", ([_BUCKET, factories.LAW_TEXT_BUCKET],))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (_ALL,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    for ocdid in _ALL:
        await factories.seed_jurisdiction(ocdid, "zz")
    yield
    await _wipe()


async def _run_and_law() -> tuple[str, str]:
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO laws (jurisdiction_ocdid, kind, url, pipeline_run_id) VALUES (%s, %s, %s, %s) RETURNING id::text",
            (_OCDID, LawKind.CHARTER, _URL, run_id),
        )
        row = await cur.fetchone()
        await conn.commit()
    assert row is not None
    return run_id, row[0]


async def _blob_id(key: str = "abc") -> str:
    return (await insert_blob(_BUCKET, key, key, "text/markdown", 3)).id


async def _file_id(key: str = "file-abc") -> str:
    return (await insert_blob(_BUCKET, key, key, "application/pdf", 3)).id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_version_reads_back_by_id_with_its_laws_kind():
    run_id, law_id = await _run_and_law()
    file_id = await _file_id()
    version = await insert_law_version(law_id, _URL, await _blob_id(), file_id, run_id)

    assert await get_law_version(version.id) == version
    assert (version.law_id, version.kind, version.file_blob_id, version.pipeline_run_id) == (law_id, LawKind.CHARTER, file_id, run_id)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_same_text_again_adds_no_row_and_is_checked_again():
    run_id, law_id = await _run_and_law()
    blob_id = await _blob_id()
    first = await insert_law_version(law_id, _URL, blob_id, await _file_id(), run_id)
    later_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)

    again = await insert_law_version(law_id, _URL, blob_id, await _file_id("file-def"), later_run)

    assert again.id == first.id
    assert (again.first_seen_at, again.pipeline_run_id, again.file_blob_id) == (first.first_seen_at, run_id, first.file_blob_id)
    assert again.last_checked_at > first.last_checked_at


@pytest.mark.integration
@pytest.mark.asyncio
async def test_touching_a_known_text_checks_it_again_and_a_new_text_is_none():
    run_id, law_id = await _run_and_law()
    blob_id = await _blob_id()
    assert await touch_law_version(law_id, blob_id) is None

    first = await insert_law_version(law_id, _URL, blob_id, await _file_id(), run_id)
    touched = await touch_law_version(law_id, blob_id)

    assert touched is not None and touched.id == first.id
    assert touched.last_checked_at > first.last_checked_at


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_changed_text_adds_a_row():
    run_id, law_id = await _run_and_law()
    first = await insert_law_version(law_id, _URL, await _blob_id("abc"), await _file_id(), run_id)
    changed = await insert_law_version(law_id, _URL, await _blob_id("def"), await _file_id(), run_id)

    assert changed.id != first.id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_last_checked_version_is_found_within_the_window():
    run_id, law_id = await _run_and_law()
    version = await insert_law_version(law_id, _URL, await _blob_id(), await _file_id(), run_id)

    checked = await get_checked_law_version(law_id, timedelta(days=1))
    assert checked is not None and checked.id == version.id

    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE law_versions SET last_checked_at = now() - interval '2 days' WHERE id::text = %s", (version.id,)
        )
        await conn.commit()
    assert await get_checked_law_version(law_id, timedelta(days=1)) is None


async def _law(ocdid: str, kind: LawKind) -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.insert_law(cur, ocdid, Law(kind=kind, url=f"https://zz.gov/{ocdid}/{kind.value}"), SYSTEM_USER_ID)
        await conn.commit()
    return law


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_newest_versions_are_one_per_law_with_parts_in_place_of_their_table_of_contents():
    run_id = await factories.collected_laws(_OCDID, days_ago=1)
    charter = await _law(_OCDID, LawKind.CHARTER)
    await factories.law_version(charter.id, run_id, _JANUARY)
    newest_charter = await factories.law_version(charter.id, run_id, _JUNE)
    statutes = await _law(_STATE_OCDID, LawKind.STATUTE)
    await factories.law_version(statutes.id, run_id, _JANUARY)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, statutes, "https://zz.gov/statutes/title-24", run_id)
        await conn.commit()
    part_version = await factories.law_version(part.id, run_id, _JANUARY)
    other = await _law(_OTHER_OCDID, LawKind.CHARTER)
    await factories.law_version(other.id, run_id, _JUNE)

    newest = await get_newest_law_versions([_OCDID, _STATE_OCDID])

    assert [version.id for version in newest] == [newest_charter, part_version]
