"""`law_versions` against real Postgres: one row per distinct text of a law, a re-read of the same text checked
again, the last checked found within a window, and the versions pipeline 2 reads: those each place's latest
pipeline 1 run read.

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
    record_law_versions_read,
    touch_law_version,
)
from database.users import SYSTEM_USER_ID
from shared.schemas import Law, LawKind, LawPartLink, SavedLaw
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


async def _part(law: SavedLaw, url: str, run_id: str, sort_order: int = 1) -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, law, LawPartLink(url=url), sort_order, run_id)
        await conn.commit()
    return part


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_versions_read_are_the_places_latest_runs_with_its_states_statutes():
    earlier = await factories.collected_laws(_OCDID, days_ago=40)
    latest = await factories.collected_laws(_OCDID, days_ago=1)
    other_run = await factories.collected_laws(_OTHER_OCDID, days_ago=1)
    code = await _law(_OCDID, LawKind.CODE)
    kept = await _part(code, "https://zz.gov/code/chapter-1", earlier)
    dropped = await _part(code, "https://zz.gov/code/chapter-2", earlier)
    kept_version = await factories.law_version(kept.id, earlier, _JANUARY)
    dropped_version = await factories.law_version(dropped.id, earlier, _JANUARY)
    statutes = await _law(_STATE_OCDID, LawKind.STATUTE)
    statutes_version = await factories.law_version(statutes.id, latest, _JANUARY)
    other = await _law(_OTHER_OCDID, LawKind.CHARTER)
    other_version = await factories.law_version(other.id, other_run, _JUNE)
    await record_law_versions_read(earlier, [kept_version, dropped_version])
    await record_law_versions_read(latest, [kept_version, statutes_version])
    await record_law_versions_read(other_run, [other_version])

    read = await get_newest_law_versions(_OCDID)

    assert [version.id for version in read] == [kept_version, statutes_version]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_later_run_that_recorded_nothing_leaves_the_last_ones_versions_read_and_a_rerun_records_once():
    run_id = await factories.collected_laws(_OCDID, days_ago=40)
    await factories.collected_laws(_OCDID, days_ago=1)
    charter = await _law(_OCDID, LawKind.CHARTER)
    version_id = await factories.law_version(charter.id, run_id, _JANUARY)
    await record_law_versions_read(run_id, [version_id])
    await record_law_versions_read(run_id, [version_id])

    read = await get_newest_law_versions(_OCDID)

    assert [version.id for version in read] == [version_id]
    assert await _rows_recorded(run_id) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_version_deleted_since_the_run_is_skipped_and_the_rest_recorded():
    run_id = await factories.collected_laws(_OCDID, days_ago=1)
    charter = await _law(_OCDID, LawKind.CHARTER)
    version_id = await factories.law_version(charter.id, run_id, _JANUARY)

    await record_law_versions_read(run_id, [version_id, "00000000-0000-0000-0000-000000000000"])

    assert await _rows_recorded(run_id) == 1


async def _rows_recorded(run_id: str) -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT count(*) FROM pipeline_run_law_versions WHERE pipeline_run_id = %s", (run_id,))
        row = await cur.fetchone()
    assert row
    return row[0]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_laws_parts_read_back_and_another_laws_do_not():
    run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    code = await _law(_OCDID, LawKind.CODE)
    charter = await _law(_OCDID, LawKind.CHARTER)
    part = await _part(code, "https://zz.gov/code/chapter-1", run)
    await _part(charter, "https://zz.gov/charter/article-1", run)

    assert [found.id for found in await laws_db.get_parts([code.id])] == [part.id]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_laws_parts_read_back_in_their_table_of_contents_order_not_the_order_saved():
    run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    code = await _law(_OCDID, LawKind.CODE)
    second = await _part(code, "https://zz.gov/code/chapter-2", run, sort_order=2)
    first = await _part(code, "https://zz.gov/code/chapter-1", run, sort_order=1)

    assert [found.id for found in await laws_db.get_parts([code.id])] == [first.id, second.id]
