import hashlib
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

import services.laws as laws_service
from database.database import get_pool
from schemas.law_pages import LawPage, PartRedirect
from services.law_pages import UnknownLaw, get_law_page, get_part_page
from services.law_versions import store_law_version
from shared.schemas import LawKind, LawPartLink
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_pages/government"
_URL = "https://ecode360.com/ZZ0001"
_TEXT = "## [Chapter 1. General Provisions](#8728142)\n\n§ 1-1. Citation of Code.\n"
_KEY = hashlib.sha256(_TEXT.encode()).hexdigest()
_FILE = b"<html><body>Chapter 1</body></html>"
_FILE_KEY = hashlib.sha256(_FILE).hexdigest()


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM blobs WHERE key = ANY(%s)", ([_KEY, _FILE_KEY],))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    yield
    await _wipe()


async def _law(run_id: str) -> str:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "INSERT INTO laws (jurisdiction_ocdid, kind, url, pipeline_run_id) VALUES (%s, %s, %s, %s) RETURNING id::text",
            (_OCDID, LawKind.CODE, _URL, run_id),
        )
        row = await cur.fetchone()
        await conn.commit()
    assert row is not None
    return row[0]


async def _stored(law_id: str, run_id: str) -> str:
    with patch("lib.storage.upload_bytes_to_storage"):
        version = await store_law_version(law_id, f"{_URL}/print", _TEXT, _FILE, "text/html", run_id)
    return version.text_blob_id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_whole_laws_page_is_its_text_rendered_once_per_stored_text():
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    law_id = await _law(run_id)
    blob_id = await _stored(law_id, run_id)
    set_cached = AsyncMock()

    with patch("lib.storage.download_bytes_from_storage", return_value=_TEXT.encode()), patch(
        "lib.cache.get_cached", new=AsyncMock(return_value=None)
    ), patch("lib.cache.set_cached", new=set_cached):
        page = await get_law_page(law_id)

    assert isinstance(page, LawPage) and page.title == "Code library"
    assert page.text is not None
    assert '<h2 id="chapter-1-general-provisions">Chapter 1. General Provisions</h2>' in page.text.body_html
    assert "8728142" not in page.text.body_html
    assert set_cached.await_args.args == (f"law_text:{blob_id}", page.text.model_dump())

    with patch("lib.storage.download_bytes_from_storage") as download, patch(
        "lib.cache.get_cached", new=AsyncMock(return_value=page.text.model_dump())
    ):
        again = await get_law_page(law_id)
    download.assert_not_called()
    assert again == page


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_law_with_parts_opens_on_its_first_part_and_each_part_has_its_page_with_its_neighbours():
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    law_id = await _law(run_id)
    listed = [LawPartLink(url=f"{_URL}/ch{n}", name=f"Chapter {n}") for n in (1, 2)]
    first, second = await laws_service.save_parts(law_id, listed, run_id)
    await _stored(first.id, run_id)

    with patch("lib.storage.download_bytes_from_storage", return_value=_TEXT.encode()), patch(
        "lib.cache.get_cached", new=AsyncMock(return_value=None)
    ), patch("lib.cache.set_cached", new=AsyncMock()):
        opened = await get_law_page(law_id)
        unread = await get_part_page(law_id, second.id)

    assert opened == PartRedirect(href=f"/laws/{law_id}/parts/{first.id}")
    assert unread.text is None and unread.meta == "Code library, part 2 of 2, not read yet"
    assert unread.previous is not None and unread.previous.label == "Chapter 1" and unread.next is None
    assert [entry.current for entry in unread.parts] == [False, True]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_part_no_longer_listed_or_asked_for_as_a_law_has_no_page():
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    law_id = await _law(run_id)
    [dropped] = await laws_service.save_parts(law_id, [LawPartLink(url=f"{_URL}/ch1", name="Chapter 1")], run_id)
    await laws_service.save_parts(law_id, [], run_id)

    with pytest.raises(UnknownLaw):
        await get_part_page(law_id, dropped.id)
    with pytest.raises(UnknownLaw):
        await get_law_page(dropped.id)
    with pytest.raises(UnknownLaw):
        await get_law_page("00000000-0000-0000-0000-000000000000")
