"""The activity feed by line: a pipeline run, a changeset's rows, or a lone row. Paged by line, so a
line never splits across pages; `core.activity_feed` folds each line's rows into what the page shows."""

from typing import LiteralString

from core.activity import summarize_activity
from database.database import get_pool
from database.users import SYSTEM_USER_ID
from schemas.activity import (
    ActivityEntry,
    ActivityLineKey,
    ActivityLinePage,
    ActivityLineSource,
    ActivityWho,
    RunEntry,
)
from schemas.common import UserRole
from shared.utils.statuses import ActivityType

# `author` is the column each source names its author's id by; `u` is the joined users row.
_WHO_CONDITIONS: dict[ActivityWho, LiteralString] = {
    ActivityWho.EVERYONE: "true",
    ActivityWho.PEOPLE: "{author} <> %(system)s::uuid",
    ActivityWho.SYSTEM: "{author} = %(system)s::uuid",
    ActivityWho.QUARANTINED: "{author} <> %(system)s::uuid AND u.role = %(quarantined_role)s",
}

# A run with no creator was started by the system, as an activity row with no user is.
_RUN_AUTHOR = "COALESCE(r.created_by_user_id, %(system)s::uuid)"

# A run's id, else the changeset its rows share, else the row itself.
_ACTIVITY_LINE_ID = "COALESCE(a.changeset_id, a.id::text)"


def _who(who: ActivityWho, author: LiteralString) -> LiteralString:
    return _WHO_CONDITIONS[who].format(author=author)


def _lines_sql(who: ActivityWho) -> LiteralString:
    return f"""
        WITH activity_lines AS (
            SELECT {_ACTIVITY_LINE_ID} AS line_id, %(activity_source)s AS source,
                   MAX(a.created_at) AS last_at
            FROM activity a
            JOIN users u ON u.id = a.user_id
            WHERE a.type = ANY(%(types)s) AND {_who(who, "a.user_id")}
            GROUP BY 1
        ),
        run_lines AS (
            SELECT r.id::text AS line_id, %(run_source)s AS source,
                   COALESCE(r.finished_at, r.created_at) AS last_at
            FROM pipeline_runs r
            JOIN users u ON u.id = {_RUN_AUTHOR}
            WHERE %(include_runs)s AND {_who(who, _RUN_AUTHOR)}
        )
        SELECT * FROM activity_lines UNION ALL SELECT * FROM run_lines
    """


def _params(activity_types: list[ActivityType], *, include_runs: bool) -> dict[str, object]:
    return {
        "system": SYSTEM_USER_ID,
        "quarantined_role": UserRole.DEFAULT.value,
        "types": [str(activity_type) for activity_type in activity_types],
        "include_runs": include_runs,
        "activity_source": ActivityLineSource.ACTIVITY.value,
        "run_source": ActivityLineSource.RUN.value,
    }


async def get_activity_lines(
    who: ActivityWho,
    activity_types: list[ActivityType],
    *,
    include_runs: bool,
    limit: int,
    offset: int,
) -> ActivityLinePage:
    """One page of lines, newest first by each line's latest time. `activity_types` never holds the
    run start and end types: a run's own line stands for them."""
    params = {**_params(activity_types, include_runs=include_runs), "limit": limit, "offset": offset}
    lines = _lines_sql(who)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(f"SELECT COUNT(*) FROM ({lines}) lines", params)
        count_row = await cur.fetchone()
        await cur.execute(
            f"SELECT line_id, source, last_at FROM ({lines}) lines "
            "ORDER BY last_at DESC, line_id LIMIT %(limit)s OFFSET %(offset)s",
            params,
        )
        keys = [
            ActivityLineKey(line_id=row[0], source=ActivityLineSource(row[1]), last_at=row[2])
            for row in await cur.fetchall()
        ]
        activity_ids = [key.line_id for key in keys if key.source == ActivityLineSource.ACTIVITY]
        run_ids = [key.line_id for key in keys if key.source == ActivityLineSource.RUN]
        entries = await _entries(cur, who, {**params, "line_ids": activity_ids})
        runs = await _runs(cur, run_ids, activity_ids)
    return ActivityLinePage(
        total=count_row[0] if count_row is not None else 0,
        keys=keys,
        entries=entries,
        runs=runs,
    )


async def count_activity_lines(
    who: ActivityWho,
    activity_types: list[ActivityType],
    *,
    include_runs: bool,
) -> int:
    """How many lines `get_activity_lines` would page through for the same filters."""
    params = _params(activity_types, include_runs=include_runs)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(f"SELECT COUNT(*) FROM ({_lines_sql(who)}) lines", params)
        row = await cur.fetchone()
    return row[0] if row is not None else 0


async def _entries(cur, who: ActivityWho, params: dict[str, object]) -> list[ActivityEntry]:
    await cur.execute(
        f"""
        SELECT a.id::text, a.type, a.jurisdiction_ocdid, a.changeset_id, a.changes, a.created_at,
               u.username, u.role, a.user_id::text,
               COALESCE(j.data->>'name', a.jurisdiction_ocdid),
               changesets.change_url
        FROM activity a
        JOIN users u ON u.id = a.user_id
        LEFT JOIN jurisdictions j ON j.jurisdiction_ocdid = a.jurisdiction_ocdid
        LEFT JOIN changesets ON changesets.id::text = a.changeset_id
        WHERE {_ACTIVITY_LINE_ID} = ANY(%(line_ids)s)
          AND a.type = ANY(%(types)s) AND {_who(who, "a.user_id")}
        ORDER BY a.created_at
        """,
        params,
    )
    return [
        ActivityEntry(
            id=row[0],
            type=row[1],
            jurisdiction_ocdid=row[2],
            jurisdiction_path=row[2],
            changeset_id=row[3],
            changes=row[4],
            created_at=row[5],
            author_name=row[6],
            author_role=row[7],
            is_system=row[8] == SYSTEM_USER_ID,
            jurisdiction_name=row[9],
            pull_request_url=row[10],
            summary=summarize_activity(row[1], row[4]),
        )
        for row in await cur.fetchall()
    ]


async def _runs(cur, run_ids: list[str], changeset_ids: list[str]) -> list[RunEntry]:
    """The page's runs, and the runs that proposed its changesets."""
    await cur.execute(
        """
        SELECT r.id::text, r.kind, r.status, r.jurisdiction_ocdid,
               COALESCE(j.data->>'name', r.jurisdiction_ocdid), r.changeset_id::text,
               u.username, u.role, u.id::text, r.created_at, r.finished_at
        FROM pipeline_runs r
        JOIN users u ON u.id = COALESCE(r.created_by_user_id, %(system)s::uuid)
        LEFT JOIN jurisdictions j ON j.jurisdiction_ocdid = r.jurisdiction_ocdid
        WHERE r.id::text = ANY(%(run_ids)s) OR r.changeset_id::text = ANY(%(changeset_ids)s)
        """,
        {"system": SYSTEM_USER_ID, "run_ids": run_ids, "changeset_ids": changeset_ids},
    )
    return [
        RunEntry(
            id=row[0],
            kind=row[1],
            status=row[2],
            jurisdiction_ocdid=row[3],
            jurisdiction_name=row[4],
            changeset_id=row[5],
            author_name=row[6],
            author_role=row[7],
            is_system=row[8] == SYSTEM_USER_ID,
            created_at=row[9],
            finished_at=row[10],
        )
        for row in await cur.fetchall()
    ]
