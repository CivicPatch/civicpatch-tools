"""Database queries for `memberships` — a person holding a post over time.

A row is one period held: holding a post twice is two rows. A move closes one and opens
another, so history is every row, and the roster timeline reads it. One *open* membership per
person per body. The writer (`database/projection.py`) rebuilds them all from facts.

`closed_at` is ours and `end_date` is the source's — disappearing from a page says someone is
gone, not when they went.
"""

import uuid
from datetime import date
from typing import AsyncGenerator

from core.membership_label import post_label
from core.projection.memberships import MEMBERSHIP_LABEL_FIELD
from core.unmatched_terms import LabelUsage
from database import claims
from database.database import get_pool
from database.post_claims import CLAIMED_LABEL_KEY, claimed_label_sql
from schemas.claims import (
    DefaultNote,
    Claim,
    ClaimKind,
    EntityType,
    Source,
)


# A membership with its post, person and organization, aliased `m`, `p`, `pe` and `o`.
MEMBERSHIP_JOINS = """
    FROM memberships m
    JOIN posts p ON p.id = m.post_id
    JOIN people pe ON pe.id = m.person_id
    JOIN organizations o ON o.id = p.organization_id
"""

# The end of the UTC day `%(as_of)s`: listed on that day is opened before it, closed at or after.
END_OF_AS_OF = "(%(as_of)s::date + 1)::timestamp AT TIME ZONE 'UTC'"


def with_post_label(row: dict) -> dict:
    """A row read with `claimed_label_sql`, its claimed label swapped for the composed post label."""
    kept = {key: value for key, value in row.items() if key != CLAIMED_LABEL_KEY}
    return {**kept, "post_label": post_label(row["role_label"], row["division_ocdid"], row[CLAIMED_LABEL_KEY])}


async def list_for_jurisdiction(
    cur, jurisdiction_ocdid: str, as_of: date | None = None
) -> list[dict]:
    await cur.execute(
        f"""
        SELECT m.id::text, m.person_id::text, m.post_id::text, m.label,
               m.start_date, m.end_date,
               -- The period, both ends; `closed_at IS NULL` is open. The pair `as_of` filters
               -- on below, so a row explains why it was included.
               m.opened_at, m.closed_at,
               pe.name AS person_name,
               membership_source_labels(m.sources) AS source_labels,
               p.role_id, p.division_ocdid,
               p.organization_id::text, o.name AS organization_name,
               p.role_label,
               {claimed_label_sql("m.post_id")} AS {CLAIMED_LABEL_KEY}
        {MEMBERSHIP_JOINS}
        WHERE p.jurisdiction_ocdid = %(jurisdiction_ocdid)s
          AND m.opened_at < COALESCE({END_OF_AS_OF}, now())
          AND (m.closed_at IS NULL OR m.closed_at >= COALESCE({END_OF_AS_OF}, now()))
        ORDER BY pe.name, p.role_id
        """,
        {"jurisdiction_ocdid": jurisdiction_ocdid, "as_of": as_of},
    )
    columns = [column.name for column in cur.description or []]
    return [with_post_label(dict(zip(columns, row))) for row in await cur.fetchall()]


async def list_by_person(
    jurisdiction_ocdid: str, as_of: date | None = None
) -> list[dict]:
    """The roster by person rather than by post; `as_of` picks the period covering that day."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        return await list_for_jurisdiction(cur, jurisdiction_ocdid, as_of)


# The same shape `people._scope` and `posts.list_page_for_state` build. Written out a third
# time rather than shared: lifting it would mean editing both of those, and this change is
# otherwise purely additive.
_STATE_PREFIX = "ocd-jurisdiction/country:us/state:{state}%"


def _with_post_label(row: dict) -> dict:
    """`posts.label` was dropped by 148, so the seat's name is composed on read.

    `role_label` goes: it is here only to compose `post_label`, and a column no sheet header
    names would just invite a second source of truth for the same wording.
    """
    composed = {
        **row,
        "post_label": post_label(row["role_label"], row["post_division_ocdid"], row[CLAIMED_LABEL_KEY]),
    }
    del composed["role_label"]
    del composed[CLAIMED_LABEL_KEY]
    return composed


# How many rows a stream hands back at a time. Matches the sheet's write chunk, so a chunk is
# read, written and dropped rather than the whole state being held to write it in pieces.
STATE_CHUNK_SIZE = 2000

# The `FROM` both the stream and the count share, so the count cannot describe a different set.
# `people` and `roles` are left out of it: both joins are on NOT NULL foreign keys, so neither
# can drop a row, and counting without them is cheaper.
_STATE_POPULATION = """
    FROM memberships m
    JOIN posts p ON p.id = m.post_id
    WHERE p.jurisdiction_ocdid LIKE %(prefix)s
"""

_STATE_ROWS = f"""
            SELECT p.jurisdiction_ocdid,
                   pe.id::text      AS person_id,
                   pe.name          AS person_name,
                   pe.other_names   AS person_other_names,
                   pe.emails        AS person_emails,
                   pe.phones        AS person_phones,
                   pe.urls          AS person_urls,
                   pe.image         AS person_image,
                   pe.cdn_image     AS person_cdn_image,
                   pe.source_urls   AS person_source_urls,
                   pe.updated_at    AS person_updated_at,
                   p.id::text       AS post_id,
                   p.role_id        AS post_role_id,
                   p.division_ocdid AS post_division_ocdid,
                   p.role_label,
                   {claimed_label_sql("m.post_id")} AS {CLAIMED_LABEL_KEY},
                   m.id::text       AS membership_id,
                   m.label          AS membership_label,
                   m.start_date     AS membership_start_date,
                   m.end_date       AS membership_end_date,
                   m.opened_at      AS membership_opened_at,
                   m.closed_at      AS membership_closed_at,
                   membership_source_labels(m.sources) AS membership_source_labels
            FROM memberships m
            JOIN posts p ON p.id = m.post_id
            JOIN people pe ON pe.id = m.person_id
            WHERE p.jurisdiction_ocdid LIKE %(prefix)s
            ORDER BY p.jurisdiction_ocdid, pe.name, pe.id, m.opened_at
"""


async def jurisdictions_with_rosters(state: str) -> list[str]:
    """Every jurisdiction in this state that open-data should hold a file for.

    An open membership is the test, because that is what `get_roster` renders. A jurisdiction
    whose last seat closed keeps its file until something rewrites it — deleting from open-data
    is a separate decision, and not one a backstop should take.
    """
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT DISTINCT p.jurisdiction_ocdid
            FROM memberships m
            JOIN posts p ON p.id = m.post_id
            WHERE p.jurisdiction_ocdid LIKE %(prefix)s
              AND m.closed_at IS NULL
            ORDER BY p.jurisdiction_ocdid
            """,
            {"prefix": _STATE_PREFIX.format(state=state.lower())},
        )
        return [row[0] for row in await cur.fetchall()]


async def count_for_state(state: str) -> int:
    """How many rows `stream_for_state` will yield.

    Asked separately because `ensure_tab` has to size the sheet's grid before the first write —
    `values.update` refuses a range past the grid — and a generator cannot say how long it is
    until it is exhausted.
    """
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT count(*) {_STATE_POPULATION}",
            {"prefix": _STATE_PREFIX.format(state=state.lower())},
        )
        row = await cur.fetchone()
    return row[0] if row else 0


async def stream_for_state(
    state: str, chunk_size: int = STATE_CHUNK_SIZE
) -> AsyncGenerator[list[dict], None]:
    """Every membership in a state, open and closed, one row per membership, in chunks.

    No `as_of` window, unlike `list_for_jurisdiction`: the sheet carries the whole history, so a
    closed row is the point rather than something to filter out. That is also what separates it
    from `people.get_roster`, whose `PERSON_MEMBERSHIPS` projection is `closed_at IS NULL` and
    cannot reach history at all.

    **Server-side cursor.** psycopg buffers a whole result set client-side otherwise, and a state
    costs about 3.5 KB a row — 20 MB for Texas today and far more at national coverage, times
    however many states are syncing at once, since each is its own workflow. A named cursor
    holds one chunk.

    **The aliases are a contract with `core.sheet.people_rows.HEADERS`** — that module
    reads rows by these names, so renaming one here empties a cell rather than raising.
    """
    pool = await get_pool()
    async with pool.connection() as conn:
        # Unique per call: two streams sharing a connection would otherwise collide on the name.
        async with conn.cursor(name=f"roster_sheet_{uuid.uuid4().hex}") as cur:
            await cur.execute(
                _STATE_ROWS, {"prefix": _STATE_PREFIX.format(state=state.lower())}
            )
            while rows := await cur.fetchmany(chunk_size):
                columns = [column.name for column in cur.description or []]
                yield [_with_post_label(dict(zip(columns, row))) for row in rows]


async def list_for_state(state: str) -> list[dict]:
    """The whole state at once. Drains `stream_for_state` rather than running its own query, so
    there is one SQL string and the two cannot describe different rows."""
    rows: list[dict] = []
    async for chunk in stream_for_state(state):
        rows.extend(chunk)
    return rows


# Grouped by the label's exact text, so each distinct wording is parsed once however many hold it.
_OPEN_MEMBERSHIP_LABELS = """
    SELECT source->>'note' AS label,
           array_agg(DISTINCT m.id::text) AS membership_ids,
           array_agg(DISTINCT p.jurisdiction_ocdid) AS jurisdiction_ocdids
    FROM memberships m
    JOIN posts p ON p.id = m.post_id
    CROSS JOIN LATERAL jsonb_array_elements(m.sources) AS source
    WHERE m.closed_at IS NULL AND source->>'note' IS NOT NULL
    GROUP BY source->>'note'
"""


async def open_membership_labels() -> list[LabelUsage]:
    """Every verbatim label on an open membership, with who carries it."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(_OPEN_MEMBERSHIP_LABELS)
        rows = await cur.fetchall()
    return [
        LabelUsage(label=label, membership_ids=tuple(ids), jurisdiction_ocdids=tuple(ocdids))
        for label, ids, ocdids in rows
    ]


async def set_membership_label(
    cur, membership_id: str, label: str | None, user_id: str, changeset_id: str
) -> None:
    """Name this person's seat. `None` says it has no name beyond the post."""
    await claim_membership_field(
        cur, membership_id, MEMBERSHIP_LABEL_FIELD, label, user_id, changeset_id
    )


async def claim_membership_field(
    cur,
    membership_id: str,
    field_path: str,
    value: str | None,
    user_id: str,
    changeset_id: str,
) -> None:
    """A human's label or term date for a membership. `None` says there is none, and outranks
    the page just as a value does.

    The claim is the whole value: the row is rewritten from the facts at the next rebuild, so
    a column written here would be a copy the next publish disagrees with.
    """
    note = DefaultNote.LABEL_SET if field_path == MEMBERSHIP_LABEL_FIELD else DefaultNote.EDITED
    await claims.upsert(
        cur,
        Claim(
            entity_type=EntityType.MEMBERSHIP,
            entity_id=membership_id,
            field_path=field_path,
            kind=ClaimKind.ACCEPT,
            value=value,
            sources=[Source(note=note)],
            changeset_id=changeset_id,
        ),
        user_id,
    )


async def open_memberships_for_persons(cur, person_ids: list[str]) -> list[dict]:
    """Every open membership these people hold: the post it is in, and the row id the
    proposal layer still looks label claims up by (step 2).

    Person id, not entity id: the editor's per-person payload carries neither. One person can
    hold more than one open membership, so this is a row per membership, not per person.
    """
    if not person_ids:
        return []
    await cur.execute(
        "SELECT id::text, person_id::text, post_id::text FROM memberships "
        "WHERE person_id = ANY(%s) AND closed_at IS NULL",
        (person_ids,),
    )
    return [
        {"id": row[0], "person_id": row[1], "post_id": row[2]}
        for row in await cur.fetchall()
    ]


async def _person_name(cur, person_id: str) -> str:
    """What a reader recognises the person by. Ids do not render in an activity feed."""
    await cur.execute("SELECT name FROM people WHERE id = %s", (person_id,))
    row = await cur.fetchone()
    return (row[0] if row else None) or person_id
