"""Queries for `law_versions`: each distinct text a law was read as, apart from the people scrape's
`source_pages`. A row is never rewritten but for `last_checked_at`."""

from datetime import timedelta
from typing import LiteralString, cast

from database.database import get_pool
from shared.schemas import LawVersion
from shared.utils.statuses import PipelineRunKind

_COLUMNS = (
    "law_versions.id::text, law_versions.law_id::text, laws.kind, law_versions.source_url, "
    "law_versions.text_blob_id::text, law_versions.file_blob_id::text, law_versions.first_seen_at, law_versions.last_checked_at, "
    "law_versions.pipeline_run_id::text, law_versions.uploaded_by_user_id::text, laws.form_of_government"
)

_SELECT = f"SELECT {_COLUMNS} FROM law_versions JOIN laws ON laws.id = law_versions.law_id"


def versions_read_sql(place: LiteralString) -> LiteralString:
    """The ids of the versions the place's latest pipeline 1 run that recorded any read, `place` the SQL for its
    ocdid. A run that ended well records what it read, a law left unread its previous versions (`core.law_versions`)."""
    # A closed enum's value, never input, so it may be spliced.
    kind = cast(LiteralString, PipelineRunKind.GOVERNING_LAW_COLLECTOR.value)
    return (
        "SELECT pipeline_run_law_versions.law_version_id FROM pipeline_run_law_versions "
        "WHERE pipeline_run_law_versions.pipeline_run_id = ("
        f"SELECT pipeline_runs.id FROM pipeline_runs WHERE pipeline_runs.jurisdiction_ocdid = {place} "
        f"AND pipeline_runs.kind = '{kind}' "
        "AND EXISTS (SELECT 1 FROM pipeline_run_law_versions listed WHERE listed.pipeline_run_id = pipeline_runs.id) "
        "ORDER BY pipeline_runs.created_at DESC LIMIT 1)"
    )


def _version(row: tuple) -> LawVersion:
    return LawVersion(
        id=row[0],
        law_id=row[1],
        kind=row[2],
        source_url=row[3],
        text_blob_id=row[4],
        file_blob_id=row[5],
        first_seen_at=row[6],
        last_checked_at=row[7],
        pipeline_run_id=row[8],
        uploaded_by_user_id=row[9],
        form_of_government=row[10],
    )


async def touch_law_version(law_id: str, text_blob_id: str) -> LawVersion | None:
    """The law's version with this text, its `last_checked_at` moved; None when the text is new."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            UPDATE law_versions SET last_checked_at = now()
            WHERE law_id::text = %s AND text_blob_id::text = %s
            RETURNING id::text
            """,
            (law_id, text_blob_id),
        )
        touched = await cur.fetchone()
        if touched is None:
            return None
        await cur.execute(f"{_SELECT} WHERE law_versions.id::text = %s", (touched[0],))
        row = await cur.fetchone()
        await conn.commit()
    assert row, "the row was just touched"
    return _version(row)


async def insert_law_version(
    law_id: str, source_url: str, text_blob_id: str, file_blob_id: str, pipeline_run_id: str
) -> LawVersion:
    """A text the law already has moves its `last_checked_at`, keeping the run and the file that first came with it."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO law_versions (law_id, source_url, text_blob_id, file_blob_id, pipeline_run_id)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (law_id, text_blob_id) DO UPDATE SET last_checked_at = now()
            RETURNING id::text
            """,
            (law_id, source_url, text_blob_id, file_blob_id, pipeline_run_id),
        )
        saved = await cur.fetchone()
        assert saved, "RETURNING always yields the saved row"
        await cur.execute(f"{_SELECT} WHERE law_versions.id::text = %s", (saved[0],))
        row = await cur.fetchone()
        await conn.commit()
    assert row, "the row was just saved"
    return _version(row)


async def get_law_version(law_version_id: str) -> LawVersion | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"{_SELECT} WHERE law_versions.id::text = %s",
            (law_version_id,),
        )
        row = await cur.fetchone()
    return _version(row) if row else None


async def get_law_versions(law_version_ids: list[str]) -> list[LawVersion]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"{_SELECT} WHERE law_versions.id = ANY(%s::uuid[])",
            (law_version_ids,),
        )
        rows = await cur.fetchall()
    return [_version(row) for row in rows]


async def get_checked_law_version(law_id: str, within: timedelta) -> LawVersion | None:
    """The law's version last checked, if within the window."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""
            {_SELECT}
            WHERE law_versions.law_id::text = %s AND law_versions.last_checked_at >= now() - %s
            ORDER BY law_versions.last_checked_at DESC LIMIT 1
            """,
            (law_id, within),
        )
        row = await cur.fetchone()
    return _version(row) if row else None


async def get_newest_law_version(law_id: str) -> LawVersion | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"{_SELECT} WHERE law_versions.law_id = %s::uuid ORDER BY law_versions.last_checked_at DESC, law_versions.id LIMIT 1",
            (law_id,),
        )
        row = await cur.fetchone()
    return _version(row) if row else None


async def get_newest_law_versions(jurisdiction_ocdid: str) -> list[LawVersion]:
    """Contract: the versions the place's latest pipeline 1 run read, in the order the laws were saved."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""
            {_SELECT}
            WHERE law_versions.id IN ({versions_read_sql("%s")})
            ORDER BY laws.created_at, laws.id
            """,
            (jurisdiction_ocdid,),
        )
        rows = await cur.fetchall()
    return [_version(row) for row in rows]


async def record_law_versions_read(pipeline_run_id: str, law_version_ids: list[str]) -> None:
    """A rerun of the same submission records nothing twice, and a version deleted since the run is skipped."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            INSERT INTO pipeline_run_law_versions (pipeline_run_id, law_version_id)
            SELECT %s::uuid, law_versions.id FROM law_versions WHERE law_versions.id = ANY(%s::uuid[])
            ON CONFLICT DO NOTHING
            """,
            (pipeline_run_id, law_version_ids),
        )
        await conn.commit()
