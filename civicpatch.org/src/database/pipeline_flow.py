"""Per-pipeline counts for the flow: runs in flight and open issues, optionally in one state."""

from database.database import get_pool
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind


async def count_runs_in_flight_by_kind(state_code: str | None) -> dict[PipelineRunKind, int]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT r.kind, COUNT(*)
            FROM pipeline_runs r
            JOIN jurisdictions j ON j.jurisdiction_ocdid = r.jurisdiction_ocdid
            WHERE r.finished_at IS NULL AND (%(state)s::text IS NULL OR j.state = %(state)s)
            GROUP BY r.kind
            """,
            {"state": state_code.lower() if state_code else None},
        )
        rows = await cur.fetchall()
    return {PipelineRunKind(row[0]): row[1] for row in rows}


async def count_open_issues_by_kind(state_code: str | None) -> dict[PipelineRunKind, int]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT r.kind, COUNT(*)
            FROM pipeline_run_issues issue
            JOIN pipeline_runs r ON r.id = issue.pipeline_run_id
            JOIN jurisdictions j ON j.jurisdiction_ocdid = r.jurisdiction_ocdid
            WHERE issue.status = %(pending)s AND (%(state)s::text IS NULL OR j.state = %(state)s)
            GROUP BY r.kind
            """,
            {"pending": PipelineIssueStatus.PENDING, "state": state_code.lower() if state_code else None},
        )
        rows = await cur.fetchall()
    return {PipelineRunKind(row[0]): row[1] for row in rows}
