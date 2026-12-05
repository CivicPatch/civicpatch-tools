"""Pipeline runs across every state, by the UTC day they started, for the calendar."""

from core.calendar_range import TimeRange
from database.database import get_pool
from psycopg.rows import dict_row
from schemas.pipeline_run_summaries import DayRun, RunCalendarDay, RunDayPage

RUN_CALENDAR_SQL = """
SELECT (pipeline_runs.created_at AT TIME ZONE 'UTC')::date AS day,
       pipeline_runs.kind,
       count(*)::int AS runs
FROM pipeline_runs
WHERE pipeline_runs.created_at >= %(start)s AND pipeline_runs.created_at < %(end)s
GROUP BY 1, 2
ORDER BY 1, 2;
"""

# LEFT JOIN: a run whose jurisdiction is gone still ran, and the cell counted it.
RUN_DAY_SQL = """
SELECT pipeline_runs.id::text AS pipeline_run_id,
       pipeline_runs.created_at,
       pipeline_runs.finished_at,
       pipeline_runs.jurisdiction_ocdid,
       j.data->>'name' AS name,
       pipeline_runs.kind,
       pipeline_runs.status,
       count(*) OVER ()::int AS total
FROM pipeline_runs
LEFT JOIN jurisdictions j USING (jurisdiction_ocdid)
WHERE pipeline_runs.created_at >= %(start)s AND pipeline_runs.created_at < %(end)s
ORDER BY pipeline_runs.created_at, pipeline_runs.id
LIMIT %(limit)s OFFSET %(offset)s;
"""


async def get_run_calendar(span: TimeRange) -> list[RunCalendarDay]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(RUN_CALENDAR_SQL, {"start": span.start, "end": span.end})
        return [RunCalendarDay(**row) for row in await cur.fetchall()]


async def get_run_day(span: TimeRange, limit: int, offset: int) -> RunDayPage:
    """`total` rides on each row, as in `get_state_day`."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            RUN_DAY_SQL,
            {"start": span.start, "end": span.end, "limit": limit, "offset": offset},
        )
        rows = await cur.fetchall()
    return RunDayPage(
        total=rows[0]["total"] if rows else 0,
        rows=[DayRun(**{k: v for k, v in row.items() if k != "total"}) for row in rows],
    )
