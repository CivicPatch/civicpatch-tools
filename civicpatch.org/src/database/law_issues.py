from database.database import get_pool
from database.pipeline_outcome_refresh import refresh_pipeline_outcomes
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind


async def supersede_earlier_law_issues(pipeline_run_id: str) -> None:
    """Only the newest pipeline 1 run of a place that has reported keeps a pending issue: a clean run clears the
    place, and a report that arrives after a newer run finished settles its own."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """WITH current_run AS (
                SELECT jurisdiction_ocdid FROM pipeline_runs WHERE id = %(run)s::uuid
            ), newest AS (
                SELECT max(run.created_at) AS created_at
                FROM pipeline_runs run JOIN current_run USING (jurisdiction_ocdid)
                WHERE run.kind = %(kind)s AND (run.finished_at IS NOT NULL OR run.id = %(run)s::uuid)
            )
            UPDATE pipeline_run_issues SET status = %(superseded)s, resolved_at = now()
            WHERE status = %(pending)s AND pipeline_run_id IN (
                SELECT run.id FROM pipeline_runs run JOIN current_run USING (jurisdiction_ocdid), newest
                WHERE run.kind = %(kind)s AND run.created_at < newest.created_at
            )
            RETURNING pipeline_run_id::text""",
            {
                "run": pipeline_run_id,
                "kind": PipelineRunKind.GOVERNING_LAW_COLLECTOR,
                "superseded": PipelineIssueStatus.SUPERSEDED,
                "pending": PipelineIssueStatus.PENDING,
            },
        )
        superseded_run_ids = [row[0] for row in await cur.fetchall()]
        await refresh_pipeline_outcomes(cur, superseded_run_ids)

