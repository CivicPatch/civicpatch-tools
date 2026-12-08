from database.database import get_pool
from schemas.blobs import Blob

_COLUMNS = "id::text, bucket, key, sha256, content_type, size_bytes, created_at"


def _blob(row: tuple) -> Blob:
    return Blob(
        id=row[0], bucket=row[1], key=row[2], sha256=row[3], content_type=row[4], size_bytes=row[5], created_at=row[6]
    )


async def insert_blob(bucket: str, key: str, sha256: str, content_type: str, size_bytes: int) -> Blob:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        # DO UPDATE, not DO NOTHING, so a row stored first by a concurrent call is still returned.
        await cur.execute(
            f"""
            INSERT INTO blobs (bucket, key, sha256, content_type, size_bytes)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (bucket, key) DO UPDATE SET key = EXCLUDED.key
            RETURNING {_COLUMNS}
            """,
            (bucket, key, sha256, content_type, size_bytes),
        )
        row = await cur.fetchone()
    assert row is not None
    return _blob(row)


async def get_blob(blob_id: str) -> Blob | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(f"SELECT {_COLUMNS} FROM blobs WHERE id::text = %s", (blob_id,))
        row = await cur.fetchone()
    return _blob(row) if row else None
