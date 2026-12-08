from psycopg import AsyncCursor
from psycopg.errors import UniqueViolation

from database.database import get_pool
from schemas.law_lists import SavedListSummary
from schemas.laws import SavedLaw
from shared.schemas import Law, LawKind

COLUMNS = "id::text, jurisdiction_ocdid, kind, url, listed_by, listed_by_url, as_of, added_by_user_id::text"


class DuplicateLaw(Exception):
    pass


def _saved(row: tuple) -> SavedLaw:
    return SavedLaw(
        id=row[0],
        jurisdiction_ocdid=row[1],
        kind=row[2],
        url=row[3],
        listed_by=row[4],
        listed_by_url=row[5],
        as_of=row[6],
        added_by_user_id=row[7],
    )


def _duplicate(jurisdiction_ocdid: str, kind: LawKind, url: str | None) -> DuplicateLaw:
    return DuplicateLaw(f"{jurisdiction_ocdid} already lists a {kind.value} at {url}")


async def get_laws(jurisdiction_ocdid: str) -> list[SavedLaw]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT {COLUMNS} FROM laws WHERE jurisdiction_ocdid = %s ORDER BY created_at, id",
            (jurisdiction_ocdid,),
        )
        rows = await cur.fetchall()
    return [_saved(row) for row in rows]


async def get_law(cur: AsyncCursor, jurisdiction_ocdid: str, law_id: str) -> SavedLaw | None:
    # Compared as text, so an id that isn't a uuid is simply not found.
    await cur.execute(
        f"SELECT {COLUMNS} FROM laws WHERE jurisdiction_ocdid = %s AND id::text = %s",
        (jurisdiction_ocdid, law_id),
    )
    row = await cur.fetchone()
    return _saved(row) if row else None


async def insert_law(
    cur: AsyncCursor, jurisdiction_ocdid: str, law: Law, added_by_user_id: str | None
) -> SavedLaw:
    try:
        await cur.execute(
            f"""INSERT INTO laws (jurisdiction_ocdid, kind, url, listed_by, listed_by_url, as_of, added_by_user_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {COLUMNS}""",
            (jurisdiction_ocdid, *_fields(law), added_by_user_id),
        )
    except UniqueViolation as error:
        raise _duplicate(jurisdiction_ocdid, law.kind, law.url) from error
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def update_law(cur: AsyncCursor, before: SavedLaw, law: Law) -> SavedLaw:
    """The row's place and who added it stay."""
    try:
        await cur.execute(
            f"""UPDATE laws SET kind = %s, url = %s, listed_by = %s, listed_by_url = %s, as_of = %s
            WHERE id::text = %s RETURNING {COLUMNS}""",
            (*_fields(law), before.id),
        )
    except UniqueViolation as error:
        raise _duplicate(before.jurisdiction_ocdid, law.kind, law.url) from error
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def delete_law(cur: AsyncCursor, jurisdiction_ocdid: str, law_id: str) -> None:
    await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s AND id::text = %s", (jurisdiction_ocdid, law_id))


async def get_places_and_list_laws(cur: AsyncCursor, jurisdiction_ocdids: list[str], listed_by_url: str) -> list[SavedLaw]:
    await cur.execute(
        f"""SELECT {COLUMNS} FROM laws
        WHERE jurisdiction_ocdid = ANY(%s) OR listed_by_url = %s ORDER BY created_at, id""",
        (jurisdiction_ocdids, listed_by_url),
    )
    return [_saved(row) for row in await cur.fetchall()]


async def get_state_law_lists(state: str) -> list[SavedListSummary]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """SELECT laws.listed_by, laws.listed_by_url, laws.kind, max(laws.as_of), count(*)
            FROM laws JOIN jurisdictions ON jurisdictions.jurisdiction_ocdid = laws.jurisdiction_ocdid
            WHERE jurisdictions.state = %s AND laws.listed_by_url IS NOT NULL
            GROUP BY laws.listed_by, laws.listed_by_url, laws.kind
            ORDER BY laws.listed_by, laws.listed_by_url""",
            (state,),
        )
        rows = await cur.fetchall()
    return [
        SavedListSummary(listed_by=row[0], listed_by_url=row[1], kind=row[2], as_of=row[3], row_count=row[4]) for row in rows
    ]


def _fields(law: Law) -> tuple:
    return (law.kind.value, law.url, law.listed_by, law.listed_by_url, law.as_of)
