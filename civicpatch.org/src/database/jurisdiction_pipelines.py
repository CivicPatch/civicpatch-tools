"""Each jurisdiction's runs in flight."""

from database.database import get_pool
from schemas.jurisdiction_pipelines import RunFact
from shared.utils.statuses import PipelineRunKind


async def get_run_facts(jurisdiction_ocdids: list[str]) -> list[RunFact]:
    if not jurisdiction_ocdids:
        return []
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT r.id::text, r.jurisdiction_ocdid, r.kind, r.status, r.progress, r.created_at
            FROM pipeline_runs r
            WHERE r.jurisdiction_ocdid = ANY(%(ocdids)s) AND r.finished_at IS NULL
            """,
            {"ocdids": jurisdiction_ocdids},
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
        )
        for row in rows
    ]
