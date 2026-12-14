from database.database import get_pool
from database.pipeline_outcome_refresh import refresh_pipeline_outcomes
from shared.utils.statuses import PipelineIssueStatus, PipelineRunStatus

_PRODUCED_A_RESULT = [PipelineRunStatus.SUCCESS, PipelineRunStatus.RESOLVED]

_SUPERSEDE = """WITH current_run AS (
        SELECT jurisdiction_ocdid, kind FROM pipeline_runs WHERE id = %(run)s::uuid AND finished_at IS NOT NULL
    ), newest AS (
        SELECT max(run.created_at) AS created_at
        FROM pipeline_runs run JOIN current_run USING (jurisdiction_ocdid, kind)
        WHERE run.status = ANY(%(produced)s)
    )
    UPDATE pipeline_run_issues SET status = %(superseded)s, resolved_at = now()
    WHERE status = %(pending)s AND pipeline_run_id IN (
        SELECT run.id FROM pipeline_runs run JOIN current_run USING (jurisdiction_ocdid, kind), newest
        WHERE run.created_at < newest.created_at
    )
    RETURNING pipeline_run_id::text"""


async def supersede_earlier_run_issues(pipeline_run_id: str) -> None:
    """Invariant: a place's newest run of a pipeline that produced a result settles its earlier runs' pending issues.
    Constraint: sweeps only once this run has finished, so an issue filed at ingest gates its auto-publish first."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _SUPERSEDE,
            {
                "run": pipeline_run_id,
                "produced": _PRODUCED_A_RESULT,
                "superseded": PipelineIssueStatus.SUPERSEDED,
                "pending": PipelineIssueStatus.PENDING,
            },
        )
        superseded_run_ids = [row[0] for row in await cur.fetchall()]
        await refresh_pipeline_outcomes(cur, superseded_run_ids)
