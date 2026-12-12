from pydantic import BaseModel, ConfigDict

from core.documents import FailingRuns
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


class PendingBlockedIssue(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    jurisdiction_name: str
    kind: PipelineRunKind
    detail: MissDetail
    failing: FailingRuns


def _miss_pairs() -> tuple[list[str], list[str]]:
    kinds: list[str] = []
    issue_types: list[str] = []
    for kind, types in MISS_ISSUE_TYPES.items():
        for issue_type in types:
            kinds.append(kind)
            issue_types.append(issue_type)
    return kinds, issue_types


async def get_pending_blocked_issues(state: str, limit: int, offset: int) -> tuple[list[PendingBlockedIssue], int]:
    """Pipelines 1 and 3's pending source_blocked issues in a state's active places, by place name then pipeline: a
    place's newest per pipeline only, since each run raises at most one and older ones describe an earlier try."""
    miss_kinds, miss_types = _miss_pairs()
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """WITH miss AS (
                SELECT * FROM unnest(%(miss_kinds)s::text[], %(miss_types)s::text[]) AS miss(kind, issue_type)
            ), newest AS (
                SELECT DISTINCT ON (run.jurisdiction_ocdid, run.kind)
                       run.jurisdiction_ocdid, run.kind,
                       COALESCE(jurisdictions.data->>'name', run.jurisdiction_ocdid) AS name, issue.data
                FROM pipeline_run_issues issue
                JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
                JOIN jurisdictions ON jurisdictions.jurisdiction_ocdid = run.jurisdiction_ocdid
                WHERE run.kind = ANY(%(kinds)s) AND issue.issue_type = %(issue_type)s AND issue.status = %(pending)s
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
            CROSS JOIN LATERAL (
                SELECT min(failing.created_at) AS since, count(*) AS runs
                FROM pipeline_runs failing
                WHERE failing.jurisdiction_ocdid = page.jurisdiction_ocdid AND failing.kind = page.kind
                  AND EXISTS (
                      SELECT 1 FROM pipeline_run_issues miss_issue JOIN miss ON miss.issue_type = miss_issue.issue_type
                      WHERE miss_issue.pipeline_run_id = failing.id AND miss.kind = page.kind
                  )
                  AND failing.created_at > COALESCE((
                      SELECT max(clean.created_at) FROM pipeline_runs clean
                      WHERE clean.jurisdiction_ocdid = page.jurisdiction_ocdid AND clean.kind = page.kind
                        AND clean.finished_at IS NOT NULL
                        AND NOT EXISTS (
                            SELECT 1 FROM pipeline_run_issues miss_issue JOIN miss ON miss.issue_type = miss_issue.issue_type
                            WHERE miss_issue.pipeline_run_id = clean.id AND miss.kind = page.kind
                        )
                  ), '-infinity'::timestamptz)
            ) streak
            ORDER BY page.name, page.jurisdiction_ocdid, page.kind""",
            {
                "miss_kinds": miss_kinds,
                "miss_types": miss_types,
                "kinds": list(MISS_ISSUE_TYPES),
                "issue_type": IssueType.SOURCE_BLOCKED,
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
