from core.coverage import classify_map_status
from database.people import IS_ON_THE_ROSTER
from database.database import get_pool
from database.changeset_predicates import LAST_COLLECTED_AT, LAST_COLLECTED_JOIN
from database.jurisdictions import FRESH_SINCE_SQL


async def get_maps_coverage() -> dict:
    """Return total/covered/covered_fresh counts by county and state, grouped by state.

    County counts come from `jurisdictions.meta_parent_ocdids`; the array contains all
    OCD ancestors (county, state, etc.) so we filter to county OCDs.
    A county with no local jurisdictions beneath it (e.g. Hawaii) counts itself as the
    coverage unit instead — otherwise it never appears, since nothing lists it as a parent.
    State counts are computed directly from j.state.

    - `covered`       = has ≥1 current people row (has-data)
    - `covered_fresh` = covered AND scraped within the freshness window
    so `stale = covered - covered_fresh` lets the map shade by staleness. The people set
    is pre-aggregated (DISTINCT once) and hash-joined — one pass, not per-row.
    """
    pool = await get_pool()
    has_people_subquery = f"""
        SELECT DISTINCT jurisdiction_ocdid
        FROM people
        WHERE {IS_ON_THE_ROSTER}
    """
    covered_fresh_filter = f"""
        COUNT(*) FILTER (
            WHERE p.jurisdiction_ocdid IS NOT NULL
              AND {LAST_COLLECTED_AT} >= {FRESH_SINCE_SQL}
        )::int AS covered_fresh
    """
    async with pool.connection() as conn, conn.cursor() as cur:
        # County-level counts
        await cur.execute(f"""
            SELECT
                j.state,
                parent_ocdid AS county_ocdid,
                COUNT(*)::int       AS total,
                COUNT(p.jurisdiction_ocdid)::int AS covered,
                {covered_fresh_filter}
            FROM jurisdictions j
            {LAST_COLLECTED_JOIN}
            CROSS JOIN LATERAL unnest(j.meta_parent_ocdids) AS parent_ocdid
            LEFT JOIN ({has_people_subquery}) p ON p.jurisdiction_ocdid = j.jurisdiction_ocdid
            WHERE j.status = 'active'
              AND parent_ocdid LIKE '%/county:%'
            GROUP BY j.state, parent_ocdid
            ORDER BY j.state, parent_ocdid
        """)
        county_rows = await cur.fetchall()

        # Every county's own row, as a coverage unit of one. Used as a fallback below for
        # counties with no local jurisdictions beneath them (e.g. Hawaii, where the county
        # itself is the unit of government) — those never appear in county_rows above,
        # since nothing lists them as a parent_ocdid. Mirrors dashboard.py's "'counties' is
        # a real local tier" fix.
        await cur.execute(f"""
            SELECT
                j.state,
                j.jurisdiction_ocdid AS county_ocdid,
                1 AS total,
                (p.jurisdiction_ocdid IS NOT NULL)::int AS covered,
                (p.jurisdiction_ocdid IS NOT NULL
                 AND {LAST_COLLECTED_AT} >= {FRESH_SINCE_SQL})::int AS covered_fresh
            FROM jurisdictions j
            {LAST_COLLECTED_JOIN}
            LEFT JOIN ({has_people_subquery}) p ON p.jurisdiction_ocdid = j.jurisdiction_ocdid
            WHERE j.status = 'active'
              AND j.level = 'counties'
        """)
        own_county_rows = await cur.fetchall()

        # State-level counts (derived from j.state — no need to store in county_ocdids)
        await cur.execute(f"""
            SELECT
                j.state,
                COUNT(*)::int       AS total,
                COUNT(p.jurisdiction_ocdid)::int AS covered,
                {covered_fresh_filter}
            FROM jurisdictions j
            {LAST_COLLECTED_JOIN}
            LEFT JOIN ({has_people_subquery}) p ON p.jurisdiction_ocdid = j.jurisdiction_ocdid
            WHERE j.status = 'active'
            GROUP BY j.state
            ORDER BY j.state
        """)
        state_rows = await cur.fetchall()

    result: dict = {}

    for state, total, covered, covered_fresh in state_rows:
        result[state] = {
            "state": {
                "ocdid": f"ocd-jurisdiction/country:us/state:{state}/government",
                "total": total,
                "covered": covered,
                "covered_fresh": covered_fresh,
            },
            "counties": {},
        }

    for state, county_ocdid, total, covered, covered_fresh in county_rows:
        if state in result:
            result[state]["counties"][county_ocdid] = {
                "total": total,
                "covered": covered,
                "covered_fresh": covered_fresh,
            }

    # Fallback only — a county with local children keeps the rollup above, which already
    # counts each one; a childless county (no entry yet) uses its own row instead.
    for state, county_ocdid, total, covered, covered_fresh in own_county_rows:
        if state in result and county_ocdid not in result[state]["counties"]:
            result[state]["counties"][county_ocdid] = {
                "total": total,
                "covered": covered,
                "covered_fresh": covered_fresh,
            }

    return result


# A place's counties with their current names, sorted by name. Its parents come from the boundary
# overlay; `%%` because the query that splices this in also takes parameters.
_COUNTIES = """
            COALESCE(
                (SELECT json_agg(
                            json_build_object('jurisdiction_ocdid', county.jurisdiction_ocdid,
                                              'name', county.data->>'name')
                            ORDER BY county.data->>'name')
                   FROM unnest(j.meta_parent_ocdids) AS parent(ocdid)
                   JOIN jurisdictions county ON county.jurisdiction_ocdid = parent.ocdid
                  WHERE parent.ocdid LIKE '%%/county:%%'),
                '[]'::json)                                                     AS counties
"""


async def get_municipality_rows_for_state(state: str, level: str = "local") -> list[dict]:
    """Name, map status, officials count, and last-verified date for every jurisdiction at
    `level` ('local' or 'counties') in `state` — feeds the municipalities/counties list page.
    Reuses classify_map_status, same as get_local_status_for_state, so the two stay
    consistent by construction.

    `needs_review` isn't included here — it requires the pull_requests domain, which this
    file doesn't own. See services.coverage.get_municipality_list, which composes this with
    the open-PR set (the same to_review signal get_state_coverage below already uses).
    """
    query = f"""
        SELECT
            j.jurisdiction_ocdid,
            j.data->>'name'                                                     AS name,
            COALESCE(pc.people_count, 0)::int                                   AS officials_count,
            {LAST_COLLECTED_AT},
            NULLIF(j.data->>'url', '') IS NOT NULL                              AS has_url,
            ({LAST_COLLECTED_AT} IS NOT NULL
             AND {LAST_COLLECTED_AT} >= {FRESH_SINCE_SQL})                      AS is_fresh,
            {_COUNTIES}
        FROM jurisdictions j
        {LAST_COLLECTED_JOIN}
        LEFT JOIN (
            SELECT jurisdiction_ocdid, COUNT(*)::int AS people_count
            FROM people
            WHERE {IS_ON_THE_ROSTER}
            GROUP BY jurisdiction_ocdid
        ) pc ON pc.jurisdiction_ocdid = j.jurisdiction_ocdid
        WHERE j.status = 'active'
          AND j.level = %s
          AND j.state = %s
        ORDER BY j.data->>'name'
    """
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(query, (level, state))
        rows = await cur.fetchall()
    return [
        {
            "jurisdiction_ocdid": jurisdiction_ocdid,
            "name": name,
            "status": classify_map_status(
                has_people=officials_count > 0, is_fresh=is_fresh, has_url=has_url
            ),
            "officials_count": officials_count,
            "last_collected_at": collected_at.isoformat() if collected_at else None,
            "counties": counties,
        }
        for jurisdiction_ocdid, name, officials_count, collected_at, has_url, is_fresh, counties in rows
    ]


async def get_local_status_for_state(state: str) -> dict[str, str]:
    """ocdid -> map status for every local jurisdiction in `state`.

    Freshness is the last collection vs the rolling window — the same definition the dashboard
    uses for "done", not `people.updated_at` (which manual edits bump). The
    FRESH/STALE/GAP/UNTRACKED call itself lives in core.coverage.
    """
    query = f"""
        SELECT
          j.jurisdiction_ocdid,
          EXISTS (
              SELECT 1 FROM people
              WHERE jurisdiction_ocdid = j.jurisdiction_ocdid AND status = 'active'
          ) AS has_people,
          ({LAST_COLLECTED_AT} IS NOT NULL AND {LAST_COLLECTED_AT} >= {FRESH_SINCE_SQL})
              AS is_fresh,
          NULLIF(j.data->>'url', '') IS NOT NULL AS has_url
        FROM jurisdictions j
        {LAST_COLLECTED_JOIN}
        WHERE j.status = 'active'
          AND j.level = 'local'
          AND j.state = %s
    """
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(query, (state,))
        rows = await cur.fetchall()
    return {
        jurisdiction_ocdid: classify_map_status(
            has_people=has_people, is_fresh=is_fresh, has_url=has_url
        )
        for jurisdiction_ocdid, has_people, is_fresh, has_url in rows
    }
