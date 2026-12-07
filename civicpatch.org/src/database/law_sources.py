from psycopg import AsyncCursor
from psycopg.errors import UniqueViolation

from database.database import get_pool
from schemas.law_source_lists import SavedListSummary
from schemas.law_sources import SavedLawSource
from shared.schemas import LawSource, LawSourceKind

COLUMNS = "id::text, jurisdiction_ocdid, kind, url, listed_by, listed_by_url, as_of, added_by_user_id::text"


class DuplicateLawSource(Exception):
    pass


def _saved(row: tuple) -> SavedLawSource:
    return SavedLawSource(
        id=row[0],
        jurisdiction_ocdid=row[1],
        kind=row[2],
        url=row[3],
        listed_by=row[4],
        listed_by_url=row[5],
        as_of=row[6],
        added_by_user_id=row[7],
    )


def _duplicate(jurisdiction_ocdid: str, kind: LawSourceKind, url: str | None) -> DuplicateLawSource:
    return DuplicateLawSource(f"{jurisdiction_ocdid} already lists a {kind.value} at {url}")


async def get_law_sources(jurisdiction_ocdid: str) -> list[SavedLawSource]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT {COLUMNS} FROM law_sources WHERE jurisdiction_ocdid = %s ORDER BY created_at, id",
            (jurisdiction_ocdid,),
        )
        rows = await cur.fetchall()
    return [_saved(row) for row in rows]


async def get_law_source(cur: AsyncCursor, jurisdiction_ocdid: str, law_source_id: str) -> SavedLawSource | None:
    # Compared as text, so an id that isn't a uuid is simply not found.
    await cur.execute(
        f"SELECT {COLUMNS} FROM law_sources WHERE jurisdiction_ocdid = %s AND id::text = %s",
        (jurisdiction_ocdid, law_source_id),
    )
    row = await cur.fetchone()
    return _saved(row) if row else None


async def insert_law_source(
    cur: AsyncCursor, jurisdiction_ocdid: str, law_source: LawSource, added_by_user_id: str | None
) -> SavedLawSource:
    try:
        await cur.execute(
            f"""INSERT INTO law_sources (jurisdiction_ocdid, kind, url, listed_by, listed_by_url, as_of, added_by_user_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {COLUMNS}""",
            (jurisdiction_ocdid, *_fields(law_source), added_by_user_id),
        )
    except UniqueViolation as error:
        raise _duplicate(jurisdiction_ocdid, law_source.kind, law_source.url) from error
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def update_law_source(cur: AsyncCursor, before: SavedLawSource, law_source: LawSource) -> SavedLawSource:
    """The row's place and who added it stay."""
    try:
        await cur.execute(
            f"""UPDATE law_sources SET kind = %s, url = %s, listed_by = %s, listed_by_url = %s, as_of = %s
            WHERE id::text = %s RETURNING {COLUMNS}""",
            (*_fields(law_source), before.id),
        )
    except UniqueViolation as error:
        raise _duplicate(before.jurisdiction_ocdid, law_source.kind, law_source.url) from error
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def delete_law_source(cur: AsyncCursor, jurisdiction_ocdid: str, law_source_id: str) -> None:
    await cur.execute("DELETE FROM law_sources WHERE jurisdiction_ocdid = %s AND id::text = %s", (jurisdiction_ocdid, law_source_id))


async def get_places_and_list_law_sources(cur: AsyncCursor, jurisdiction_ocdids: list[str], listed_by_url: str) -> list[SavedLawSource]:
    await cur.execute(
        f"""SELECT {COLUMNS} FROM law_sources
        WHERE jurisdiction_ocdid = ANY(%s) OR listed_by_url = %s ORDER BY created_at, id""",
        (jurisdiction_ocdids, listed_by_url),
    )
    return [_saved(row) for row in await cur.fetchall()]


async def get_state_law_source_lists(state: str) -> list[SavedListSummary]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """SELECT law_sources.listed_by, law_sources.listed_by_url, law_sources.kind, max(law_sources.as_of), count(*)
            FROM law_sources JOIN jurisdictions ON jurisdictions.jurisdiction_ocdid = law_sources.jurisdiction_ocdid
            WHERE jurisdictions.state = %s AND law_sources.listed_by_url IS NOT NULL
            GROUP BY law_sources.listed_by, law_sources.listed_by_url, law_sources.kind
            ORDER BY law_sources.listed_by, law_sources.listed_by_url""",
            (state,),
        )
        rows = await cur.fetchall()
    return [
        SavedListSummary(listed_by=row[0], listed_by_url=row[1], kind=row[2], as_of=row[3], row_count=row[4]) for row in rows
    ]


def _fields(law_source: LawSource) -> tuple:
    return (law_source.kind.value, law_source.url, law_source.listed_by, law_source.listed_by_url, law_source.as_of)
