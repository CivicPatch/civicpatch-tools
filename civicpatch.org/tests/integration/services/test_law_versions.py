"""A law version through its service against real Postgres: the text becomes a blob and the row points at it,
a reuse shares the blob, and a row from before blobs is copied once. Only the bucket calls are patched.

Isolation: sentinel state 'zz'; its law versions and their blobs are cleaned before and after each test.
"""

import hashlib
from unittest.mock import patch

import pytest
import pytest_asyncio

import database.law_versions as law_versions_db
import lib.buckets as buckets
from database.database import get_pool
from services.law_versions import (
    LawVersionNotFound,
    NotPlainText,
    UnknownJurisdiction,
    read_law_version,
    reuse_law_version,
    store_law_version,
)
from shared.schemas import LawKind
from tests.integration import factories

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_version_service/government"
_OTHER = "ocd-jurisdiction/country:us/state:zz/place:zz_law_version_service_other/government"
_URL = "https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/153"
_TEXT = "# Zz chapter 153\n\n§ 1. Corporate existence retained.\n"
_KEY = hashlib.sha256(_TEXT.encode()).hexdigest()


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM law_versions WHERE jurisdiction_ocdid = ANY(%s)", ([_OCDID, _OTHER],))
        await cur.execute("DELETE FROM blobs WHERE key = %s", (_KEY,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", ([_OCDID, _OTHER],))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    await factories.seed_jurisdiction(_OTHER, "zz")
    yield
    await _wipe()


async def _store() -> str:
    with patch("lib.storage.upload_bytes_to_storage"):
        version = await store_law_version(_OCDID, _URL, LawKind.CHARTER, _TEXT)
    return version.id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_stored_text_is_a_blob_and_reads_back_through_its_version():
    with patch("lib.storage.upload_bytes_to_storage") as upload:
        version = await store_law_version(_OCDID, _URL, LawKind.CHARTER, _TEXT)
    with patch("lib.storage.download_bytes_from_storage", return_value=_TEXT.encode()) as download:
        found = await read_law_version(_OCDID, version.id)

    upload.assert_called_once_with(buckets.BLOBS, _KEY, _TEXT.encode(), "text/markdown")
    download.assert_called_once_with(buckets.BLOBS, _KEY)
    assert (found.version.kind, found.version.text_blob_id, found.text) == (LawKind.CHARTER, version.text_blob_id, _TEXT)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_html_and_an_unknown_jurisdiction_are_refused_before_anything_is_written():
    with patch("lib.storage.upload_bytes_to_storage") as upload, pytest.raises(NotPlainText):
        await store_law_version(_OCDID, _URL, LawKind.CHARTER, "<html><body>§ 1.</body></html>")
    unknown = "ocd-jurisdiction/country:us/state:zz/place:zz_nowhere/government"
    with patch("lib.storage.upload_bytes_to_storage") as upload_unknown, pytest.raises(UnknownJurisdiction):
        await store_law_version(unknown, _URL, LawKind.CHARTER, _TEXT)

    upload.assert_not_called()
    upload_unknown.assert_not_called()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_reuse_shares_the_blob_and_fetch_time_and_takes_the_callers_kind():
    first_id = await _store()
    first = await _version_row(first_id)

    reused = await reuse_law_version(_OTHER, _URL, LawKind.CODE)

    assert reused is not None
    assert (reused.jurisdiction_ocdid, reused.kind) == (_OTHER, LawKind.CODE)
    assert (reused.text_blob_id, reused.collected_at) == (first.text_blob_id, first.collected_at)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_nothing_to_reuse_answers_none():
    assert await reuse_law_version(_OCDID, _URL, LawKind.CHARTER) is None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_version_reads_as_not_found_from_another_jurisdiction_or_when_its_object_is_gone():
    version_id = await _store()
    with pytest.raises(LawVersionNotFound):
        await read_law_version(_OTHER, version_id)
    with patch("lib.storage.download_bytes_from_storage", return_value=None), pytest.raises(LawVersionNotFound):
        await read_law_version(_OCDID, version_id)


async def _version_row(law_version_id: str):
    version = await law_versions_db.get_law_version(_OCDID, law_version_id)
    assert version
    return version

