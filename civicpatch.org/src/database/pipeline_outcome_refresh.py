"""Keeps `pipeline_outcomes` equal to what `pipeline_runs` and `pipeline_run_issues` say, per (jurisdiction, pipeline).

Every function that writes a run or a run's issue calls `refresh_pipeline_outcomes` in its own transaction;
`tests/unit/database/test_pipeline_outcome_writers.py` fails when a new file starts writing those tables.
"""

from typing import Any, LiteralString

from psycopg import AsyncCursor

from schemas.jurisdiction_pipelines import PipelineOutcome
from shared.utils.statuses import PipelineIssueStatus, PipelineRunStatus

_PAIRS_OF_RUNS: LiteralString = """
    SELECT DISTINCT jurisdiction_ocdid, kind FROM pipeline_runs WHERE id = ANY(%(run_ids)s::uuid[])
"""

_EVERY_PAIR: LiteralString = """
    SELECT DISTINCT jurisdiction_ocdid, kind FROM pipeline_runs
"""

# Taken in a statement of its own, so the recompute after it starts from a snapshot that includes whatever a
# concurrent writer of the same pair committed while this one waited. Sorted, so two writers can't deadlock.
_LOCK: LiteralString = """
    SELECT pg_advisory_xact_lock(hashtextextended(pairs.jurisdiction_ocdid || ' ' || pairs.kind, 0))
    FROM (""" + _PAIRS_OF_RUNS + """ ORDER BY 1, 2) pairs
"""

# Recomputed from the runs, never adjusted, so a missed or repeated refresh can't drift. The outcome reads the
# finished run started last, skipping a cancelled one: runs can overlap, and the newer start reflects the
# current code and settings.
_UPSERT: LiteralString = """
    ,
    latest AS (
        SELECT DISTINCT ON (run.jurisdiction_ocdid, run.kind)
               run.jurisdiction_ocdid, run.kind, run.id, run.status, run.finished_at
        FROM pipeline_runs run
        JOIN pairs ON pairs.jurisdiction_ocdid = run.jurisdiction_ocdid AND pairs.kind = run.kind
        WHERE run.finished_at IS NOT NULL AND run.status <> %(cancelled)s
        ORDER BY run.jurisdiction_ocdid, run.kind, run.created_at DESC
    ),
    in_flight AS (
        SELECT DISTINCT ON (run.jurisdiction_ocdid, run.kind)
               run.jurisdiction_ocdid, run.kind, run.id, run.status, run.updated_at
        FROM pipeline_runs run
        JOIN pairs ON pairs.jurisdiction_ocdid = run.jurisdiction_ocdid AND pairs.kind = run.kind
        WHERE run.finished_at IS NULL
        ORDER BY run.jurisdiction_ocdid, run.kind, run.created_at DESC
    )
    INSERT INTO pipeline_outcomes (
        jurisdiction_ocdid, kind, outcome, latest_run_id, latest_status, latest_finished_at, issue_types,
        running_run_id, running_step, running_updated_at
    )
    SELECT pairs.jurisdiction_ocdid, pairs.kind,
           CASE
               WHEN latest.id IS NULL THEN %(not_run)s
               WHEN latest.status = %(error)s THEN %(failed)s
               WHEN issues.types IS NOT NULL THEN %(warning)s
               ELSE %(ok)s
           END,
           latest.id, latest.status, latest.finished_at, COALESCE(issues.types, '{}'),
           in_flight.id, in_flight.status, in_flight.updated_at
    FROM pairs
    LEFT JOIN latest ON latest.jurisdiction_ocdid = pairs.jurisdiction_ocdid AND latest.kind = pairs.kind
    LEFT JOIN in_flight ON in_flight.jurisdiction_ocdid = pairs.jurisdiction_ocdid AND in_flight.kind = pairs.kind
    LEFT JOIN LATERAL (
        SELECT array_agg(issue.issue_type ORDER BY issue.issue_type) AS types
        FROM pipeline_run_issues issue
        WHERE issue.pipeline_run_id = latest.id AND issue.status = %(pending)s
    ) issues ON true
    ON CONFLICT (jurisdiction_ocdid, kind) DO UPDATE SET
        outcome = EXCLUDED.outcome,
        latest_run_id = EXCLUDED.latest_run_id,
        latest_status = EXCLUDED.latest_status,
        latest_finished_at = EXCLUDED.latest_finished_at,
        issue_types = EXCLUDED.issue_types,
        running_run_id = EXCLUDED.running_run_id,
        running_step = EXCLUDED.running_step,
        running_updated_at = EXCLUDED.running_updated_at
"""

_REFRESH: LiteralString = "WITH pairs AS (" + _PAIRS_OF_RUNS + ")" + _UPSERT
_REBUILD: LiteralString = "WITH pairs AS (" + _EVERY_PAIR + ")" + _UPSERT


def _rule_params() -> dict[str, Any]:
    return {
        "cancelled": PipelineRunStatus.CANCELLED,
        "error": PipelineRunStatus.ERROR,
        "pending": PipelineIssueStatus.PENDING,
        "failed": PipelineOutcome.FAILED,
        "warning": PipelineOutcome.WARNING,
        "not_run": PipelineOutcome.NOT_RUN,
        "ok": PipelineOutcome.OK,
    }


async def refresh_pipeline_outcomes(cur: AsyncCursor, run_ids: list[str]) -> None:
    """Recompute the rows of the pipelines these runs belong to, inside the caller's transaction."""
    if not run_ids:
        return
    await cur.execute(_LOCK, {"run_ids": run_ids})
    await cur.execute(_REFRESH, _rule_params() | {"run_ids": run_ids})


async def rebuild_pipeline_outcomes(cur: AsyncCursor) -> int:
    """Recreate every row from the runs, inside the caller's transaction. Returns the rows written."""
    await cur.execute("DELETE FROM pipeline_outcomes")
    await cur.execute(_REBUILD, _rule_params())
    return cur.rowcount
