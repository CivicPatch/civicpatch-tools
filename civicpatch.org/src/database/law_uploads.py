from psycopg import AsyncCursor

from database.database import get_pool
from shared.schemas import LawUpload

_COLUMNS = (
    "law_uploads.id::text, law_uploads.law_id::text, law_uploads.url, law_uploads.file_blob_id::text, "
    "law_uploads.uploaded_by_user_id::text, law_uploads.created_at"
)


def _upload(row: tuple) -> LawUpload:
    return LawUpload(
        id=row[0], law_id=row[1], url=row[2], file_blob_id=row[3], uploaded_by_user_id=row[4], created_at=row[5]
    )


async def insert_law_upload(
    cur: AsyncCursor, jurisdiction_ocdid: str, law_id: str, file_blob_id: str, uploaded_by_user_id: str
) -> LawUpload | None:
    """The url is the law's as this row is written. None when the place has no such whole law."""
    await cur.execute(
        f"""INSERT INTO law_uploads (law_id, url, file_blob_id, uploaded_by_user_id)
        SELECT laws.id, laws.url, %s, %s FROM laws
        WHERE laws.jurisdiction_ocdid = %s AND laws.id::text = %s AND laws.part_of_law_id IS NULL
        RETURNING {_COLUMNS}""",
        (file_blob_id, uploaded_by_user_id, jurisdiction_ocdid, law_id),
    )
    row = await cur.fetchone()
    return _upload(row) if row else None


async def get_current_law_uploads(law_ids: list[str]) -> list[LawUpload]:
    """Each law's newest upload made for the url it has now: a url saved since leaves the file behind."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""SELECT DISTINCT ON (law_uploads.law_id) {_COLUMNS}
            FROM law_uploads JOIN laws ON laws.id = law_uploads.law_id AND laws.url = law_uploads.url
            WHERE law_uploads.law_id = ANY(%s::uuid[])
            ORDER BY law_uploads.law_id, law_uploads.created_at DESC, law_uploads.id""",
            (law_ids,),
        )
        rows = await cur.fetchall()
    return [_upload(row) for row in rows]


async def get_law_upload(upload_id: str) -> LawUpload | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(f"SELECT {_COLUMNS} FROM law_uploads WHERE law_uploads.id::text = %s", (upload_id,))
        row = await cur.fetchone()
    return _upload(row) if row else None


async def delete_law_uploads(cur: AsyncCursor, law_id: str) -> list[LawUpload]:
    await cur.execute(f"DELETE FROM law_uploads WHERE law_uploads.law_id = %s::uuid RETURNING {_COLUMNS}", (law_id,))
    return [_upload(row) for row in await cur.fetchall()]
