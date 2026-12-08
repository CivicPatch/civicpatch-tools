"""A stored file: the same bytes are one row however often or concurrently they are stored, the object is put every
time, and a failed upload leaves no row."""

import asyncio
import hashlib
from unittest.mock import patch

import pytest
import pytest_asyncio

import lib.buckets as buckets
from database.database import get_pool
from services.blobs import BlobNotFound, read_blob, store_blob

_BODY = b"# Zylaw city charter\n\n\xc2\xa7 1. The council has five members.\n"
_SHA256 = hashlib.sha256(_BODY).hexdigest()
_CONTENT_TYPE = "text/markdown"


async def _rows() -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT count(*) FROM blobs WHERE bucket = %s AND key = %s", (buckets.BLOBS, _SHA256))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


@pytest_asyncio.fixture(autouse=True)
async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM blobs WHERE key = %s", (_SHA256,))
    yield
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM blobs WHERE key = %s", (_SHA256,))


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_bytes_go_to_the_blobs_bucket_under_their_hash():
    with patch("lib.storage.upload_bytes_to_storage") as upload:
        blob = await store_blob(_BODY, _CONTENT_TYPE)

    upload.assert_called_once_with(buckets.BLOBS, _SHA256, _BODY, _CONTENT_TYPE)
    assert (blob.bucket, blob.key, blob.sha256) == (buckets.BLOBS, _SHA256, _SHA256)
    assert (blob.content_type, blob.size_bytes) == (_CONTENT_TYPE, len(_BODY))


@pytest.mark.integration
@pytest.mark.asyncio
async def test_the_same_bytes_twice_are_one_row_and_put_both_times():
    with patch("lib.storage.upload_bytes_to_storage") as upload:
        first = await store_blob(_BODY, _CONTENT_TYPE)
        second = await store_blob(_BODY, _CONTENT_TYPE)

    assert first.id == second.id
    assert upload.call_count == 2
    assert await _rows() == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_two_stores_at_once_are_one_row():
    with patch("lib.storage.upload_bytes_to_storage"):
        first, second = await asyncio.gather(store_blob(_BODY, _CONTENT_TYPE), store_blob(_BODY, _CONTENT_TYPE))

    assert first.id == second.id
    assert await _rows() == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_failed_upload_leaves_no_row():
    with patch("lib.storage.upload_bytes_to_storage", side_effect=IOError("refused")), pytest.raises(IOError):
        await store_blob(_BODY, _CONTENT_TYPE)

    assert await _rows() == 0


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_stored_blob_is_read_back_from_its_bucket_and_key():
    with patch("lib.storage.upload_bytes_to_storage"):
        blob = await store_blob(_BODY, _CONTENT_TYPE)
    with patch("lib.storage.download_bytes_from_storage", return_value=_BODY) as download:
        body = await read_blob(blob.id)

    download.assert_called_once_with(buckets.BLOBS, _SHA256)
    assert body == _BODY


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_unknown_blob_or_a_missing_object_is_not_found():
    with pytest.raises(BlobNotFound):
        await read_blob("00000000-0000-0000-0000-000000000000")
    with patch("lib.storage.upload_bytes_to_storage"):
        blob = await store_blob(_BODY, _CONTENT_TYPE)
    with patch("lib.storage.download_bytes_from_storage", return_value=None), pytest.raises(BlobNotFound):
        await read_blob(blob.id)
