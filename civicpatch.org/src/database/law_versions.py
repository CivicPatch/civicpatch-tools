"""Queries for `law_versions`: the texts the governing_law_collector read, apart
from the people scrape's `source_pages`. Write-once."""

from datetime import datetime, timedelta

from database.database import get_pool
from shared.schemas import LawKind, LawVersion

_COLUMNS = "id::text, jurisdiction_ocdid, source_url, kind, text_blob_id::text, collected_at"


def _version(row: tuple) -> LawVersion:
    return LawVersion(
        id=row[0], jurisdiction_ocdid=row[1], source_url=row[2], kind=row[3], text_blob_id=row[4], collected_at=row[5]
    )


async def insert_law_version(
    jurisdiction_ocdid: str, source_url: str, kind: LawKind, text_blob_id: str, collected_at: datetime | None
) -> LawVersion:
    """`collected_at` None is now; a reused version keeps the time its text was actually fetched."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""
            INSERT INTO law_versions (jurisdiction_ocdid, source_url, kind, text_blob_id, collected_at)
            VALUES (%s, %s, %s, %s, coalesce(%s, now()))
            RETURNING {_COLUMNS}
            """,
            (jurisdiction_ocdid, source_url, kind, text_blob_id, collected_at),
        )
        row = await cur.fetchone()
        await conn.commit()
    assert row, "RETURNING always yields the inserted row"
    return _version(row)


async def get_law_version(jurisdiction_ocdid: str, law_version_id: str) -> LawVersion | None:
    """None for an id that is not one of this jurisdiction's versions."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT {_COLUMNS} FROM law_versions WHERE jurisdiction_ocdid = %s AND id::text = %s",
            (jurisdiction_ocdid, law_version_id),
        )
        row = await cur.fetchone()
    return _version(row) if row else None


async def get_recent_law_version(source_url: str, within: timedelta) -> LawVersion | None:
    """The newest version any jurisdiction collected from this url within the window."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""
            SELECT {_COLUMNS} FROM law_versions
            WHERE source_url = %s AND collected_at >= now() - %s
            ORDER BY collected_at DESC LIMIT 1
            """,
            (source_url, within),
        )
        row = await cur.fetchone()
    return _version(row) if row else None
