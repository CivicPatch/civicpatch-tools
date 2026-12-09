"""A law version through its service against real Postgres: the text and its file become blobs and the row on its
law points at both. Only the bucket calls are patched.

Isolation: sentinel state 'zz'; its laws, their versions and blobs are cleaned before and after each test.
"""

import hashlib
from unittest.mock import call, patch

import pytest
import pytest_asyncio

import lib.buckets as buckets
from database.database import get_pool
from services.law_versions import (
    LawVersionNotFound,
    NotPlainText,
    UnknownLaw,
    get_checked_law_version,
    read_law_version,
    store_law_version,
)
from shared.schemas import LawKind
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_version_service/government"
_URL = "https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/153"
_TEXT = "# Zz chapter 153\n\n§ 1. Corporate existence retained.\n"
_KEY = hashlib.sha256(_TEXT.encode()).hexdigest()
_FILE = b"<html><body><h1>Zz chapter 153</h1></body></html>"
_FILE_KEY = hashlib.sha256(_FILE).hexdigest()
_CHANGED_FILE = b"<html><body><h1>Zz chapter 153</h1><p>Printed today</p></body></html>"
_NO_LAW = "00000000-0000-0000-0000-000000000000"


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


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_stored_text_and_its_file_are_blobs_and_the_text_reads_back_through_its_version():
    run_id, law_id = await _run_and_law()
    with patch("lib.storage.upload_bytes_to_storage") as upload:
        version = await store_law_version(law_id, _URL, _TEXT, _FILE, "text/html", run_id)
    with patch("lib.storage.download_bytes_from_storage", return_value=_TEXT.encode()) as download:
        found = await read_law_version(version.id)

    assert upload.call_args_list == [
        call(buckets.BLOBS, _KEY, _TEXT.encode(), "text/markdown"),
        call(buckets.BLOBS, _FILE_KEY, _FILE, "text/html"),
    ]
    download.assert_called_once_with(buckets.BLOBS, _KEY)
    assert (found.version.kind, found.version.law_id, found.text) == (LawKind.CHARTER, law_id, _TEXT)
    assert found.version.file_blob_id is not None and found.version.file_blob_id != found.version.text_blob_id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_same_text_from_a_changed_file_keeps_the_first_file_and_uploads_no_other():
    run_id, law_id = await _run_and_law()
    with patch("lib.storage.upload_bytes_to_storage"):
        first = await store_law_version(law_id, _URL, _TEXT, _FILE, "text/html", run_id)
    with patch("lib.storage.upload_bytes_to_storage") as upload:
        again = await store_law_version(law_id, _URL, _TEXT, _CHANGED_FILE, "text/html", run_id)

    upload.assert_called_once_with(buckets.BLOBS, _KEY, _TEXT.encode(), "text/markdown")
    assert (again.id, again.file_blob_id) == (first.id, first.file_blob_id)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_html_and_an_unknown_law_are_refused_before_anything_is_written():
    run_id, law_id = await _run_and_law()
    with patch("lib.storage.upload_bytes_to_storage") as upload, pytest.raises(NotPlainText):
        await store_law_version(law_id, _URL, "<html><body>§ 1.</body></html>", _FILE, "text/html", run_id)
    with patch("lib.storage.upload_bytes_to_storage") as upload_unknown, pytest.raises(UnknownLaw):
        await store_law_version(_NO_LAW, _URL, _TEXT, _FILE, "text/html", run_id)

    upload.assert_not_called()
    upload_unknown.assert_not_called()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_law_checked_today_answers_its_version_and_one_never_read_none():
    run_id, law_id = await _run_and_law()
    assert await get_checked_law_version(law_id) is None

    with patch("lib.storage.upload_bytes_to_storage"):
        version = await store_law_version(law_id, _URL, _TEXT, _FILE, "text/html", run_id)

    checked = await get_checked_law_version(law_id)
    assert checked is not None and checked.id == version.id
    with pytest.raises(UnknownLaw):
        await get_checked_law_version(_NO_LAW)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_version_whose_object_is_gone_reads_as_not_found():
    run_id, law_id = await _run_and_law()
    with patch("lib.storage.upload_bytes_to_storage"):
        version = await store_law_version(law_id, _URL, _TEXT, _FILE, "text/html", run_id)

    with patch("lib.storage.download_bytes_from_storage", return_value=None), pytest.raises(LawVersionNotFound):
        await read_law_version(version.id)
    with pytest.raises(LawVersionNotFound):
        await read_law_version(_NO_LAW)
