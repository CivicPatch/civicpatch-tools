"""`law_versions` against real Postgres: inserted, read back only as its
jurisdiction's, and the same url collectable again.

Isolation: sentinel state 'zz' and a sentinel blob bucket, cleaned before and after each test.
"""

from datetime import timedelta

import pytest
import pytest_asyncio

from database.blobs import insert_blob
from database.database import get_pool
from database.law_versions import (
    get_law_version,
    get_recent_law_version,
    insert_law_version,
)
from shared.schemas import LawKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_pages/government"
_OTHER = "ocd-jurisdiction/country:us/state:zz/place:zz_law_pages_other/government"
_URL = "https://legislature.vermont.gov/statutes/section/24/039/01304"
_BUCKET = "zz-law-versions"


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM law_versions WHERE jurisdiction_ocdid = ANY(%s)", ([_OCDID, _OTHER],))
        await cur.execute("DELETE FROM blobs WHERE bucket = %s", (_BUCKET,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", ([_OCDID, _OTHER],))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    await factories.seed_jurisdiction(_OTHER, "zz")
    yield
    await _wipe()


async def _blob_id(key: str = "abc") -> str:
    return (await insert_blob(_BUCKET, key, key, "text/markdown", 3)).id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_page_is_read_back_only_by_its_jurisdiction():
    blob_id = await _blob_id()
    page = await insert_law_version(_OCDID, _URL, LawKind.CHARTER, blob_id, None)

    assert await get_law_version(_OCDID, page.id) == page
    assert (page.source_url, page.kind, page.text_blob_id) == (_URL, LawKind.CHARTER, blob_id)
    assert await get_law_version(_OTHER, page.id) is None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_same_url_may_be_collected_again():
    first = await insert_law_version(_OCDID, _URL, LawKind.STATUTE, await _blob_id("abc"), None)
    second = await insert_law_version(_OCDID, _URL, LawKind.STATUTE, await _blob_id("def"), None)

    assert first.id != second.id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_newest_page_for_a_url_is_found_within_the_window_from_any_jurisdiction():
    page = await insert_law_version(_OCDID, _URL, LawKind.STATUTE, await _blob_id(), None)

    recent = await get_recent_law_version(_URL, timedelta(days=1))
    assert recent and (recent.id, recent.jurisdiction_ocdid) == (page.id, _OCDID)

    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("UPDATE law_versions SET collected_at = now() - interval '2 days' WHERE id = %s", (page.id,))
        await conn.commit()
    assert await get_recent_law_version(_URL, timedelta(days=1)) is None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_reused_page_keeps_its_blob_and_fetch_time_and_takes_its_own_kind():
    first = await insert_law_version(_OCDID, _URL, LawKind.CODE, await _blob_id(), None)
    reused = await insert_law_version(_OTHER, _URL, LawKind.CHARTER, first.text_blob_id, first.collected_at)

    assert (reused.jurisdiction_ocdid, reused.kind) == (_OTHER, LawKind.CHARTER)
    assert (reused.text_blob_id, reused.collected_at) == (first.text_blob_id, first.collected_at)

