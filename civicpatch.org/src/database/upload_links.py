from datetime import datetime, timedelta

from psycopg import AsyncCursor
from pydantic import BaseModel, ConfigDict

from database.database import get_pool
from schemas.documents import DocumentDescription


class IssuedLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    expires_at: datetime


class ValidLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    jurisdiction_ocdid: str
    description: DocumentDescription
    created_by_user_id: str


async def insert_upload_link(
    jurisdiction_ocdid: str, description: DocumentDescription, token_hash: str, created_by_user_id: str, lifetime: timedelta
) -> IssuedLink:
    """Deletes the expired links in the same transaction, so they never pile up."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM upload_links WHERE expires_at <= now()")
        await cur.execute(
            """INSERT INTO upload_links (jurisdiction_ocdid, description, token_hash, created_by_user_id, expires_at)
            VALUES (%s, %s::jsonb, %s, %s::uuid, now() + %s)
            RETURNING id::text, expires_at""",
            (jurisdiction_ocdid, description.model_dump_json(), token_hash, created_by_user_id, lifetime),
        )
        row = await cur.fetchone()
    assert row is not None
    return IssuedLink(id=row[0], expires_at=row[1])


async def get_upload_link(link_id: str, token_hash: str) -> ValidLink | None:
    """None for an unknown, used or expired link, or a wrong token."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """SELECT id::text, jurisdiction_ocdid, description, created_by_user_id::text FROM upload_links
            WHERE id::text = %s AND token_hash = %s AND expires_at > now()""",
            (link_id, token_hash),
        )
        row = await cur.fetchone()
    if row is None:
        return None
    return ValidLink(
        id=row[0],
        jurisdiction_ocdid=row[1],
        description=DocumentDescription.model_validate(row[2]),
        created_by_user_id=row[3],
    )


async def delete_upload_link(cur: AsyncCursor, link_id: str, token_hash: str) -> bool:
    """False when another use, or the clock, got it first: only one use deletes it."""
    await cur.execute(
        "DELETE FROM upload_links WHERE id::text = %s AND token_hash = %s AND expires_at > now()",
        (link_id, token_hash),
    )
    return cur.rowcount == 1
