"""Each jurisdiction's outcome per pipeline, decided once in SQL so the list, its paging and the counts agree."""

from typing import Any, LiteralString

from core.jurisdiction_search import build_tsquery
from database.database import get_pool
from schemas.jurisdiction_pipelines import (
    CellKey,
    IssueFact,
    JurisdictionRef,
    OutcomeCount,
    OutcomeFact,
    OutcomeFilter,
    PipelineOutcome,
)
from schemas.pagination import pagination_offset
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind

# One row per (jurisdiction in scope, pipeline). The outcome itself is decided where `pipeline_outcomes` is
# written (database/pipeline_outcome_refresh.py); a pipeline with no row there has never run.
_CELLS: LiteralString = """
    WITH scope AS (
        SELECT j.jurisdiction_ocdid, COALESCE(j.data->>'name', j.jurisdiction_ocdid) AS name, j.state,
               ran.jurisdiction_ocdid IS NOT NULL AS has_run
        FROM jurisdictions j
        LEFT JOIN (
            SELECT jurisdiction_ocdid FROM pipeline_outcomes
            WHERE latest_run_id IS NOT NULL OR running_step IS NOT NULL
            GROUP BY jurisdiction_ocdid
        ) ran ON ran.jurisdiction_ocdid = j.jurisdiction_ocdid
        WHERE j.status = 'active'
          AND (%(state)s::text IS NULL OR j.state = %(state)s)
          AND (%(ocdids)s::text[] IS NULL OR j.jurisdiction_ocdid = ANY(%(ocdids)s))
          AND (%(name_tsquery)s::text IS NULL
               OR to_tsvector('simple', j.search_text) @@ to_tsquery('simple', %(name_tsquery)s))
    ),
    cells AS (
        SELECT s.jurisdiction_ocdid, s.name, s.state, s.has_run, k.kind,
               COALESCE(o.outcome, %(not_run)s) AS outcome,
               o.latest_run_id, o.latest_status, o.latest_finished_at,
               COALESCE(o.issue_types, '{}') AS latest_issue_types,
               o.running_step, o.running_updated_at
        FROM scope s
        CROSS JOIN unnest(%(kinds)s::text[]) AS k(kind)
        LEFT JOIN pipeline_outcomes o ON o.jurisdiction_ocdid = s.jurisdiction_ocdid AND o.kind = k.kind
    )
"""

# Whether one cell answers the filter. Running is its own question and ignores the outcome and issue picks.
_CELL_MATCHES: LiteralString = """
    CASE WHEN %(running)s THEN
        running_step IS NOT NULL
        AND (%(pipeline)s::text IS NULL OR kind = %(pipeline)s)
        AND (%(step)s::text IS NULL OR running_step = %(step)s)
    ELSE
        (cardinality(%(outcomes)s::text[]) = 0 OR outcome = ANY(%(outcomes)s::text[]))
        AND (%(pipeline)s::text IS NULL OR kind = %(pipeline)s)
        AND (cardinality(%(issue_types)s::text[]) = 0 OR latest_issue_types && %(issue_types)s::text[])
    END
"""

_OUTCOME_RANK: LiteralString = """
    CASE outcome WHEN %(failed)s THEN 0 WHEN %(warning)s THEN 1 WHEN %(not_run)s THEN 2 ELSE 3 END
"""


def _params(
    *,
    state_code: str | None,
    ocdids: list[str] | None = None,
    name_query: str | None = None,
) -> dict[str, Any]:
    return {
        "state": state_code.lower() if state_code else None,
        "ocdids": ocdids,
        "name_tsquery": build_tsquery(name_query or "") or None,
        "kinds": [kind.value for kind in PipelineRunKind],
        "failed": PipelineOutcome.FAILED,
        "warning": PipelineOutcome.WARNING,
        "not_run": PipelineOutcome.NOT_RUN,
    }


def _filter_params(outcome_filter: OutcomeFilter) -> dict[str, Any]:
    ocdids = [outcome_filter.jurisdiction_ocdid] if outcome_filter.jurisdiction_ocdid else None
    return _params(state_code=outcome_filter.state_code, ocdids=ocdids, name_query=outcome_filter.name_query) | {
        "outcomes": [outcome.value for outcome in outcome_filter.outcomes],
        "running": outcome_filter.running,
        "pipeline": outcome_filter.pipeline,
        "issue_types": sorted(outcome_filter.issue_types),
        "step": outcome_filter.step,
    }


async def get_outcome_page(
    outcome_filter: OutcomeFilter, page: int, per_page: int
) -> tuple[list[JurisdictionRef], int]:
    """Jurisdictions with a run first: with `running`, most recently active first, else worst first;
    then never-run ones, by name."""
    params = _filter_params(outcome_filter) | {"limit": per_page, "offset": pagination_offset(page, per_page)}
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _CELLS
            + """
            , rows AS (
                SELECT jurisdiction_ocdid, name, state, has_run,
                       MIN("""
            + _OUTCOME_RANK
            + """) AS worst,
                       MAX(running_updated_at) AS running_latest,
                       BOOL_OR("""
            + _CELL_MATCHES
            + """) AS matches
                FROM cells
                GROUP BY jurisdiction_ocdid, name, state, has_run
            )
            SELECT jurisdiction_ocdid, name, state, COUNT(*) OVER() AS total_count
            FROM rows
            WHERE matches
            ORDER BY has_run DESC,
                     CASE WHEN %(running)s THEN running_latest END DESC NULLS LAST,
                     worst, name, jurisdiction_ocdid
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            params,
        )
        rows = await cur.fetchall()
    total = rows[0][3] if rows else 0
    return [
        JurisdictionRef(jurisdiction_ocdid=row[0], jurisdiction_name=row[1], state=row[2]) for row in rows
    ], total


async def get_matching_cells(outcome_filter: OutcomeFilter) -> list[CellKey]:
    """Cells of jurisdictions that have run: a never-run one has no issue to narrow to."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _CELLS
            + """
            SELECT jurisdiction_ocdid, kind
            FROM cells
            WHERE has_run AND """
            + _CELL_MATCHES,
            _filter_params(outcome_filter),
        )
        rows = await cur.fetchall()
    return [CellKey(jurisdiction_ocdid=row[0], kind=PipelineRunKind(row[1])) for row in rows]


async def get_outcome_facts(jurisdiction_ocdids: list[str]) -> list[OutcomeFact]:
    if not jurisdiction_ocdids:
        return []
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _CELLS
            + """
            SELECT jurisdiction_ocdid, kind, outcome, latest_run_id::text, latest_status, latest_finished_at
            FROM cells
            """,
            _params(state_code=None, ocdids=jurisdiction_ocdids),
        )
        rows = await cur.fetchall()
    return [
        OutcomeFact(
            jurisdiction_ocdid=row[0],
            kind=PipelineRunKind(row[1]),
            outcome=PipelineOutcome(row[2]),
            latest_run_id=row[3],
            latest_status=row[4],
            latest_finished_at=row[5],
        )
        for row in rows
    ]


async def get_pending_issue_facts(jurisdiction_ocdids: list[str]) -> list[IssueFact]:
    if not jurisdiction_ocdids:
        return []
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """
            SELECT r.jurisdiction_ocdid, r.kind, issue.pipeline_run_id::text, issue.issue_type
            FROM pipeline_run_issues issue
            JOIN pipeline_runs r ON r.id = issue.pipeline_run_id
            WHERE r.jurisdiction_ocdid = ANY(%(ocdids)s) AND issue.status = %(pending)s
            ORDER BY issue.created_at
            """,
            {"ocdids": jurisdiction_ocdids, "pending": PipelineIssueStatus.PENDING},
        )
        rows = await cur.fetchall()
    return [
        IssueFact(
            jurisdiction_ocdid=row[0],
            kind=PipelineRunKind(row[1]),
            pipeline_run_id=row[2],
            issue_type=row[3],
        )
        for row in rows
    ]


async def count_outcomes_by_kind(state_code: str | None) -> dict[PipelineRunKind, list[OutcomeCount]]:
    """Over jurisdictions that have run anything; the never-run ones are `count_never_run`'s."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _CELLS
            + """
            SELECT kind, outcome, COUNT(*)
            FROM cells
            WHERE has_run
            GROUP BY kind, outcome
            """,
            _params(state_code=state_code),
        )
        rows = await cur.fetchall()
    counts: dict[PipelineRunKind, list[OutcomeCount]] = {}
    for kind, outcome, count in rows:
        counts.setdefault(PipelineRunKind(kind), []).append(OutcomeCount(outcome=PipelineOutcome(outcome), count=count))
    return counts


async def count_running_by_step(state_code: str | None) -> dict[PipelineRunKind, dict[str, int]]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _CELLS
            + """
            SELECT kind, running_step, COUNT(*)
            FROM cells
            WHERE running_step IS NOT NULL
            GROUP BY kind, running_step
            """,
            _params(state_code=state_code),
        )
        rows = await cur.fetchall()
    counts: dict[PipelineRunKind, dict[str, int]] = {}
    for kind, step, count in rows:
        counts.setdefault(PipelineRunKind(kind), {})[step] = count
    return counts


async def count_never_run(state_code: str | None) -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            _CELLS
            + """
            SELECT COUNT(DISTINCT jurisdiction_ocdid)
            FROM cells
            WHERE NOT has_run
            """,
            _params(state_code=state_code),
        )
        row = await cur.fetchone()
    return row[0] if row else 0
