import asyncio
import hashlib

import database.blobs as blobs_db
import lib.buckets as buckets
import lib.storage as storage
from schemas.blobs import Blob


async def store_blob(body: bytes, content_type: str) -> Blob:
    sha256 = hashlib.sha256(body).hexdigest()
    # Put even when the row exists: nonprod buckets expire objects while dev rows stay.
    # boto3 is synchronous and would block the event loop, as in `law_versions`.
    await asyncio.to_thread(storage.upload_bytes_to_storage, buckets.BLOBS, sha256, body, content_type)
    return await blobs_db.insert_blob(buckets.BLOBS, sha256, sha256, content_type, len(body))


class BlobNotFound(Exception):
    pass


async def read_blob(blob_id: str) -> bytes:
    """Refuses a blob whose row or object is gone: nonprod buckets expire objects while dev rows stay."""
    blob = await blobs_db.get_blob(blob_id)
    if blob is None:
        raise BlobNotFound(blob_id)
    body = await asyncio.to_thread(storage.download_bytes_from_storage, blob.bucket, blob.key)
    if body is None:
        raise BlobNotFound(blob_id)
    return body
