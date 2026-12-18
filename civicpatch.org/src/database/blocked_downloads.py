from typing import LiteralString

from pydantic import BaseModel, ConfigDict

from core.documents import FailingRuns
from core.law_reads import PendingLawIssue
from database.database import get_pool
from shared.utils.issue_types import IssueType
from shared.utils.run_reports import MissDetail
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind

# What each downloading pipeline files when it collected nothing it needed; a clean run filed none of them.
MISS_ISSUE_TYPES: dict[PipelineRunKind, list[IssueType]] = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: [IssueType.GOVERNING_LAW_NOT_FOUND, IssueType.SOURCE_BLOCKED],
    PipelineRunKind.PEOPLE_COLLECTOR: [
        IssueType.SOURCE_BLOCKED,
        IssueType.NO_ROSTER_FOUND,
        IssueType.DOMAIN_INACTIVE,
        IssueType.DOMAIN_NAVIGATION_ERROR,
    ],
}


LAW_MISSES: dict[PipelineRunKind, list[IssueType]] = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: [IssueType.GOVERNING_LAW_NOT_FOUND, IssueType.SOURCE_BLOCKED],
}
LISTED_ISSUE_TYPES: dict[PipelineRunKind, list[IssueType]] = {
    **LAW_MISSES,
    PipelineRunKind.PEOPLE_COLLECTOR: [IssueType.SOURCE_BLOCKED],
}


class PendingBlockedIssue(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    jurisdiction_name: str
    kind: PipelineRunKind
    detail: MissDetail
    failing: FailingRuns


def _pairs(types_by_kind: dict[PipelineRunKind, list[IssueType]]) -> tuple[list[str], list[str]]:
    kinds: list[str] = []
    issue_types: list[str] = []
    for kind, types in types_by_kind.items():
        for issue_type in types:
            kinds.append(kind)
            issue_types.append(issue_type)
    return kinds, issue_types


def failing_streak_sql(place: LiteralString, kind: LiteralString) -> LiteralString:
    """The `since` and `runs` of `FailingRuns` for one place and pipeline, `place` and `kind` the SQL for them; the
    query must define `miss` (pairs of pipeline kind and issue type)."""
    return (
        "SELECT min(failing.created_at) AS since, count(*) AS runs FROM pipeline_runs failing "
        f"WHERE failing.jurisdiction_ocdid = {place} AND failing.kind = {kind} "
        "AND EXISTS (SELECT 1 FROM pipeline_run_issues miss_issue JOIN miss ON miss.issue_type = miss_issue.issue_type "
        f"WHERE miss_issue.pipeline_run_id = failing.id AND miss.kind = {kind}) "
        "AND failing.created_at > COALESCE(("
        "SELECT max(clean.created_at) FROM pipeline_runs clean "
        f"WHERE clean.jurisdiction_ocdid = {place} AND clean.kind = {kind} AND clean.finished_at IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM pipeline_run_issues miss_issue JOIN miss ON miss.issue_type = miss_issue.issue_type "
        f"WHERE miss_issue.pipeline_run_id = clean.id AND miss.kind = {kind})"
        "), '-infinity'::timestamptz)"
    )


async def get_pending_blocked_issues(
    state: str, listed: dict[PipelineRunKind, list[IssueType]], limit: int, offset: int
) -> tuple[list[PendingBlockedIssue], int]:
    miss_kinds, miss_types = _pairs(MISS_ISSUE_TYPES)
    listed_kinds, listed_types = _pairs(listed)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""WITH miss AS (
                SELECT * FROM unnest(%(miss_kinds)s::text[], %(miss_types)s::text[]) AS miss(kind, issue_type)
            ), listed AS (
                SELECT * FROM unnest(%(listed_kinds)s::text[], %(listed_types)s::text[]) AS listed(kind, issue_type)
            ), newest AS (
                SELECT DISTINCT ON (run.jurisdiction_ocdid, run.kind)
                       run.jurisdiction_ocdid, run.kind,
                       COALESCE(jurisdictions.data->>'name', run.jurisdiction_ocdid) AS name, issue.data
                FROM pipeline_run_issues issue
                JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
                JOIN jurisdictions ON jurisdictions.jurisdiction_ocdid = run.jurisdiction_ocdid
                JOIN listed ON listed.kind = run.kind AND listed.issue_type = issue.issue_type
                WHERE issue.status = %(pending)s
                  AND jurisdictions.state = %(state)s AND jurisdictions.status = 'active'
                ORDER BY run.jurisdiction_ocdid, run.kind, issue.created_at DESC
            ), page AS (
                SELECT jurisdiction_ocdid, kind, name, data, COUNT(*) OVER() AS total
                FROM newest
                ORDER BY name, jurisdiction_ocdid, kind
                LIMIT %(limit)s OFFSET %(offset)s
            )
            SELECT page.jurisdiction_ocdid, page.kind, page.name, page.data, page.total, streak.since, streak.runs
            FROM page
            CROSS JOIN LATERAL ({failing_streak_sql("page.jurisdiction_ocdid", "page.kind")}) streak
            ORDER BY page.name, page.jurisdiction_ocdid, page.kind""",
            {
                "miss_kinds": miss_kinds,
                "miss_types": miss_types,
                "listed_kinds": listed_kinds,
                "listed_types": listed_types,
                "pending": PipelineIssueStatus.PENDING,
                "state": state,
                "limit": limit,
                "offset": offset,
            },
        )
        rows = await cur.fetchall()
    total = rows[0][4] if rows else 0
    issues = [
        PendingBlockedIssue(
            jurisdiction_ocdid=row[0],
            kind=row[1],
            jurisdiction_name=row[2],
            detail=MissDetail.model_validate(row[3]),
            failing=FailingRuns(since=row[5], runs=row[6]),
        )
        for row in rows
    ]
    return issues, total


async def get_pending_law_issue(jurisdiction_ocdid: str) -> PendingLawIssue | None:
    """Contract: the place's newest pending pipeline 1 miss, the only one a run leaves (`supersede_earlier_run_issues`)."""
    kind = PipelineRunKind.GOVERNING_LAW_COLLECTOR
    issue_types = MISS_ISSUE_TYPES[kind]
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"""WITH miss AS (
                SELECT %(kind)s::text AS kind, unnest(%(issue_types)s::text[]) AS issue_type
            ), newest AS (
                SELECT issue.data FROM pipeline_run_issues issue
                JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
                WHERE run.jurisdiction_ocdid = %(place)s AND run.kind = %(kind)s
                  AND issue.issue_type = ANY(%(issue_types)s) AND issue.status = %(pending)s
                ORDER BY issue.created_at DESC LIMIT 1
            )
            SELECT newest.data, streak.since, streak.runs
            FROM newest
            CROSS JOIN LATERAL ({failing_streak_sql("%(place)s", "%(kind)s")}) streak""",
            {
                "kind": kind,
                "issue_types": [issue_type.value for issue_type in issue_types],
                "place": jurisdiction_ocdid,
                "pending": PipelineIssueStatus.PENDING,
            },
        )
        row = await cur.fetchone()
    if row is None:
        return None
    failing = FailingRuns(since=row[1], runs=row[2]) if row[2] else None
    return PendingLawIssue(detail=MissDetail.model_validate(row[0]), failing=failing)
