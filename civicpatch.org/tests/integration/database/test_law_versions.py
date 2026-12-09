"""`law_versions` against real Postgres: one row per distinct text of a law, a re-read of the same text checked
again, and the last checked found within a window.

Isolation: sentinel state 'zz' and a sentinel blob bucket, cleaned before and after each test.
"""

from datetime import timedelta

import pytest
import pytest_asyncio

from database.blobs import insert_blob
from database.database import get_pool
from database.law_versions import get_checked_law_version, get_law_version, insert_law_version, touch_law_version
from shared.schemas import LawKind
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_pages/government"
_URL = "https://legislature.vermont.gov/statutes/section/24/039/01304"
_BUCKET = "zz-law-versions"


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM blobs WHERE bucket = %s", (_BUCKET,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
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
