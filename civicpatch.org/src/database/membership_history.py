from datetime import date
from typing import LiteralString

from database.database import get_pool
from database.memberships import END_OF_AS_OF, MEMBERSHIP_JOINS, with_post_label
from database.people import IS_ON_THE_ROSTER, PERSON_JSON, labelled
from database.post_claims import CLAIMED_LABEL_KEY, claimed_label_sql
from schemas.memberships import MembershipPeriod

# Days are UTC days, so a page anywhere reads the same history. Listed on day D is found before
# D ended and not found gone by then: opened_on <= D and (closed_on null or closed_on > D).
_PERIODS: LiteralString = f"""
    SELECT m.id::text AS id, m.person_id::text AS person_id, pe.name AS person_name,
           m.post_id::text AS post_id, p.role_label, p.division_ocdid,
           {claimed_label_sql("m.post_id")} AS {CLAIMED_LABEL_KEY},
           p.organization_id::text AS organization_id, o.name AS organization_name,
           p.jurisdiction_ocdid, m.label, m.start_date, m.end_date,
           (m.opened_at AT TIME ZONE 'UTC')::date AS opened_on,
           (m.closed_at AT TIME ZONE 'UTC')::date AS closed_on,
           membership_source_labels(m.sources) AS source_labels,
           COALESCE((
               SELECT array_agg(DISTINCT source->>'url')
               FROM jsonb_array_elements(m.sources) AS source
               WHERE source->>'url' IS NOT NULL
           ), '{{}}') AS source_urls
    {MEMBERSHIP_JOINS}
"""

# The memberships held on a day, shown as open: shadowing `memberships` with this lets every
# unaliased fragment of `PERSON_JSON` and `IS_ON_THE_ROSTER` read that day unchanged.
_MEMBERSHIPS_HELD_ON: LiteralString = f"""
    memberships AS (
        SELECT id, post_id, organization_id, person_id, start_date, end_date, opened_at,
               NULL::timestamptz AS closed_at, label, sources
        FROM public.memberships
        WHERE person_id IN (SELECT id FROM people WHERE jurisdiction_ocdid = %(jurisdiction_ocdid)s)
          AND opened_at < {END_OF_AS_OF}
          AND (closed_at IS NULL OR closed_at >= {END_OF_AS_OF})
    )
"""


async def _periods(query: LiteralString, scope: str) -> list[MembershipPeriod]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(query, {"scope": scope})
        columns = [column.name for column in cur.description or []]
        # `division_ocdid` is read only to compose the label; the model ignores it.
        return [MembershipPeriod(**with_post_label(dict(zip(columns, row)))) for row in await cur.fetchall()]


async def get_for_jurisdiction(jurisdiction_ocdid: str) -> list[MembershipPeriod]:
    return await _periods(
        f"{_PERIODS} WHERE p.jurisdiction_ocdid = %(scope)s ORDER BY m.opened_at, pe.name, m.id",
        jurisdiction_ocdid,
    )


async def get_for_person(person_id: str) -> list[MembershipPeriod]:
    return await _periods(
        f"{_PERIODS} WHERE m.person_id = %(scope)s::uuid ORDER BY m.opened_at DESC, m.id",
        person_id,
    )


async def get_roster_on(jurisdiction_ocdid: str, as_of: date) -> list[dict]:
    """The roster as it stood at the end of the UTC day `as_of`, in `people.get_roster`'s shape."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""
            WITH {_MEMBERSHIPS_HELD_ON}
            SELECT {PERSON_JSON} FROM people
            WHERE jurisdiction_ocdid = %(jurisdiction_ocdid)s AND {IS_ON_THE_ROSTER}
            ORDER BY name, id
            """,
            {"jurisdiction_ocdid": jurisdiction_ocdid, "as_of": as_of},
        )
        return [labelled(row[0]) for row in await cur.fetchall()]
