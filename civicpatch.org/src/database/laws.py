from psycopg import AsyncCursor
from psycopg.errors import UniqueViolation

from database.database import get_pool
from shared.schemas import Law, LawKind, LawPartLink, SavedLaw

COLUMNS = (
    "laws.id::text, laws.jurisdiction_ocdid, laws.kind, laws.url, laws.name, laws.citation, laws.source_url, "
    "laws.added_by_user_id::text, laws.pipeline_run_id::text, laws.part_of_law_id::text, laws.sort_order, "
    "laws.form_of_government"
)


class DuplicateLaw(Exception):
    pass


def _saved(row: tuple) -> SavedLaw:
    return SavedLaw(
        id=row[0],
        jurisdiction_ocdid=row[1],
        kind=row[2],
        url=row[3],
        name=row[4],
        citation=row[5],
        source_url=row[6],
        added_by_user_id=row[7],
        pipeline_run_id=row[8],
        part_of_law_id=row[9],
        sort_order=row[10],
        form_of_government=row[11],
    )


def _duplicate(jurisdiction_ocdid: str, kind: LawKind) -> DuplicateLaw:
    return DuplicateLaw(f"{jurisdiction_ocdid} already has a {kind.value}; save again to replace it")


async def get_laws(jurisdiction_ocdid: str) -> list[SavedLaw]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""SELECT {COLUMNS} FROM laws WHERE laws.jurisdiction_ocdid = %s AND laws.part_of_law_id IS NULL
            ORDER BY laws.created_at, laws.id""",
            (jurisdiction_ocdid,),
        )
        rows = await cur.fetchall()
    return [_saved(row) for row in rows]


async def get_state_laws(state: str) -> list[SavedLaw]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""SELECT {COLUMNS} FROM laws JOIN jurisdictions ON jurisdictions.jurisdiction_ocdid = laws.jurisdiction_ocdid
            WHERE jurisdictions.state = %s AND laws.part_of_law_id IS NULL
            ORDER BY laws.jurisdiction_ocdid, laws.created_at, laws.id""",
            (state,),
        )
        rows = await cur.fetchall()
    return [_saved(row) for row in rows]


async def get_law(cur: AsyncCursor, jurisdiction_ocdid: str, law_id: str) -> SavedLaw | None:
    # Compared as text, so an id that isn't a uuid is simply not found.
    await cur.execute(
        f"SELECT {COLUMNS} FROM laws WHERE laws.jurisdiction_ocdid = %s AND laws.id::text = %s",
        (jurisdiction_ocdid, law_id),
    )
    row = await cur.fetchone()
    return _saved(row) if row else None


async def get_part_by_url(cur: AsyncCursor, url: str) -> SavedLaw | None:
    """Any place's part at this url: the same page is one part wherever it is read."""
    await cur.execute(
        f"SELECT {COLUMNS} FROM laws WHERE laws.url = %s AND laws.part_of_law_id IS NOT NULL ORDER BY laws.id LIMIT 1",
        (url,),
    )
    row = await cur.fetchone()
    return _saved(row) if row else None


async def get_places_laws(cur: AsyncCursor, jurisdiction_ocdids: list[str]) -> list[SavedLaw]:
    """Laws only, not their parts."""
    await cur.execute(
        f"""SELECT {COLUMNS} FROM laws WHERE laws.jurisdiction_ocdid = ANY(%s) AND laws.part_of_law_id IS NULL
        ORDER BY laws.created_at, laws.id""",
        (jurisdiction_ocdids,),
    )
    return [_saved(row) for row in await cur.fetchall()]


async def insert_law(cur: AsyncCursor, jurisdiction_ocdid: str, law: Law, added_by_user_id: str) -> SavedLaw:
    try:
        await cur.execute(
            f"""INSERT INTO laws (jurisdiction_ocdid, kind, url, name, citation, source_url, added_by_user_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {COLUMNS}""",
            (jurisdiction_ocdid, *_fields(law), added_by_user_id),
        )
    except UniqueViolation as error:
        raise _duplicate(jurisdiction_ocdid, law.kind) from error
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def insert_part(cur: AsyncCursor, law: SavedLaw, part: LawPartLink, sort_order: int, pipeline_run_id: str) -> SavedLaw:
    """A url already saved under the law answers its row, keeping the run that first saved it; its name and order
    are the newest run's, as the table of contents now lists it."""
    await cur.execute(
        f"""INSERT INTO laws (jurisdiction_ocdid, kind, url, name, sort_order, form_of_government, part_of_law_id, pipeline_run_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (part_of_law_id, url) WHERE part_of_law_id IS NOT NULL
        DO UPDATE SET name = EXCLUDED.name, sort_order = EXCLUDED.sort_order, form_of_government = EXCLUDED.form_of_government
        RETURNING {COLUMNS}""",
        (law.jurisdiction_ocdid, law.kind.value, part.url, part.name, sort_order, part.form_of_government, law.id, pipeline_run_id),
    )
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def save_parts(cur: AsyncCursor, law: SavedLaw, parts: list[LawPartLink], pipeline_run_id: str) -> list[SavedLaw]:
    """The listed parts in order; a part no longer listed keeps its row and versions, with no place in the law.
    The law's row is locked first, so two runs saving one state's law list it one after the other."""
    await cur.execute("SELECT 1 FROM laws WHERE laws.id = %s::uuid FOR UPDATE", (law.id,))
    await cur.execute("UPDATE laws SET sort_order = NULL WHERE laws.part_of_law_id = %s::uuid", (law.id,))
    saved = []
    for sort_order, part in enumerate(parts, start=1):
        saved.append(await insert_part(cur, law, part, sort_order, pipeline_run_id))
    return saved


async def get_parts(law_ids: list[str]) -> list[SavedLaw]:
    """The parts each law's table of contents lists now, in its order."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""SELECT {COLUMNS} FROM laws WHERE laws.part_of_law_id = ANY(%s::uuid[]) AND laws.sort_order IS NOT NULL
            ORDER BY laws.part_of_law_id, laws.sort_order""",
            (law_ids,),
        )
        rows = await cur.fetchall()
    return [_saved(row) for row in rows]


async def get_every_part(law_ids: list[str]) -> list[SavedLaw]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""SELECT {COLUMNS} FROM laws WHERE laws.part_of_law_id = ANY(%s::uuid[])
            ORDER BY laws.part_of_law_id, laws.sort_order NULLS LAST, laws.id""",
            (law_ids,),
        )
        rows = await cur.fetchall()
    return [_saved(row) for row in rows]


async def get_law_by_id(law_id: str) -> SavedLaw | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(f"SELECT {COLUMNS} FROM laws WHERE laws.id::text = %s", (law_id,))
        row = await cur.fetchone()
    return _saved(row) if row else None


async def update_law(cur: AsyncCursor, before: SavedLaw, law: Law) -> SavedLaw:
    """The row's place, kind and source stay."""
    await cur.execute(
        f"""UPDATE laws SET url = %s, name = %s, citation = %s, source_url = %s
        WHERE laws.id::text = %s RETURNING {COLUMNS}""",
        (law.url, law.name, law.citation, law.source_url, before.id),
    )
    row = await cur.fetchone()
    assert row is not None
    return _saved(row)


async def delete_law(cur: AsyncCursor, jurisdiction_ocdid: str, law_id: str) -> None:
    await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s AND id::text = %s", (jurisdiction_ocdid, law_id))


def _fields(law: Law) -> tuple:
    return (law.kind.value, law.url, law.name, law.citation, law.source_url)
