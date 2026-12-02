"""Runs by jurisdiction: who has a run in flight, and each one's runs per pipeline."""

from database.database import get_pool
from schemas.jurisdiction_pipelines import JurisdictionRef, RunFact
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus


async def get_jurisdictions_with_runs_in_flight(
    state_code: str | None, page: int, per_page: int
) -> tuple[list[JurisdictionRef], int]:
    """Most recently active first, so the busiest corner of a pass leads the page."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT j.jurisdiction_ocdid, COALESCE(j.data->>'name', j.jurisdiction_ocdid), j.state,
                   COUNT(*) OVER() AS total_count
            FROM jurisdictions j
            JOIN LATERAL (
                SELECT MAX(r.updated_at) AS latest
                FROM pipeline_runs r
                WHERE r.jurisdiction_ocdid = j.jurisdiction_ocdid AND r.finished_at IS NULL
            ) in_flight ON in_flight.latest IS NOT NULL
            WHERE (%(state)s::text IS NULL OR j.state = %(state)s)
            ORDER BY in_flight.latest DESC, j.jurisdiction_ocdid
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            {
                "state": state_code.lower() if state_code else None,
                "limit": per_page,
                "offset": (page - 1) * per_page,
            },
        )
        rows = await cur.fetchall()
    total = rows[0][3] if rows else 0
    return [
        JurisdictionRef(jurisdiction_ocdid=row[0], jurisdiction_name=row[1], state=row[2])
        for row in rows
    ], total


async def get_run_facts(jurisdiction_ocdids: list[str]) -> list[RunFact]:
    """Every run in flight for these jurisdictions, and each pipeline's last successful run."""
    if not jurisdiction_ocdids:
        return []
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT r.id::text, r.jurisdiction_ocdid, r.kind, r.status, r.progress, r.created_at, r.finished_at
            FROM pipeline_runs r
            WHERE r.jurisdiction_ocdid = ANY(%(ocdids)s) AND r.finished_at IS NULL
            UNION ALL
            SELECT * FROM (
                SELECT DISTINCT ON (r.jurisdiction_ocdid, r.kind)
                       r.id::text, r.jurisdiction_ocdid, r.kind, r.status, r.progress, r.created_at, r.finished_at
                FROM pipeline_runs r
                WHERE r.jurisdiction_ocdid = ANY(%(ocdids)s) AND r.status = %(success)s
                ORDER BY r.jurisdiction_ocdid, r.kind, r.finished_at DESC
            ) last_success
            """,
            {"ocdids": jurisdiction_ocdids, "success": PipelineRunStatus.SUCCESS},
        )
        rows = await cur.fetchall()
    return [
        RunFact(
            pipeline_run_id=row[0],
            jurisdiction_ocdid=row[1],
            kind=PipelineRunKind(row[2]),
            status=row[3],
            progress=row[4],
            created_at=row[5],
            finished_at=row[6],
        )
        for row in rows
    ]
