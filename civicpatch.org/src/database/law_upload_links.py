from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from database.database import get_pool


class IssuedLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    expires_at: datetime


class UsedLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    law_id: str
    created_by_user_id: str


async def insert_law_upload_link(
    law_id: str, token_sha256: str, created_by_user_id: str, lifetime: timedelta
) -> IssuedLink:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """INSERT INTO law_upload_links (law_id, token_sha256, created_by_user_id, expires_at)
            VALUES (%s::uuid, %s, %s::uuid, now() + %s)
            RETURNING id::text, expires_at""",
            (law_id, token_sha256, created_by_user_id, lifetime),
        )
        row = await cur.fetchone()
    assert row is not None
    return IssuedLink(id=row[0], expires_at=row[1])


async def use_law_upload_link(link_id: str, token_sha256: str) -> UsedLink | None:
    """Deletes the link, so only one use gets it back. None for an unknown, used or expired link, or a wrong token."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """DELETE FROM law_upload_links USING laws
            WHERE law_upload_links.id::text = %s AND law_upload_links.token_sha256 = %s
              AND law_upload_links.expires_at > now() AND laws.id = law_upload_links.law_id
            RETURNING laws.jurisdiction_ocdid, laws.id::text, law_upload_links.created_by_user_id::text""",
            (link_id, token_sha256),
        )
        row = await cur.fetchone()
    if row is None:
        return None
    return UsedLink(jurisdiction_ocdid=row[0], law_id=row[1], created_by_user_id=row[2])
