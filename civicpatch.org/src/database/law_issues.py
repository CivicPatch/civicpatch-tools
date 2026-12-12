from pydantic import BaseModel, ConfigDict

from database.database import get_pool
from shared.utils.issue_types import IssueType
from shared.utils.run_reports import MissDetail
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind


class PendingLawIssue(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    jurisdiction_name: str
    detail: MissDetail


async def get_pending_blocked_law_issues(state: str, limit: int, offset: int) -> tuple[list[PendingLawIssue], int]:
    """Pipeline 1's pending source_blocked issues in a state's active places, by place name: a place's newest only,
    since each run raises at most one and older ones describe an earlier try."""
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """WITH newest AS (
                SELECT DISTINCT ON (run.jurisdiction_ocdid)
                       run.jurisdiction_ocdid, COALESCE(jurisdictions.data->>'name', run.jurisdiction_ocdid) AS name,
                       issue.data
                FROM pipeline_run_issues issue
                JOIN pipeline_runs run ON run.id = issue.pipeline_run_id
                JOIN jurisdictions ON jurisdictions.jurisdiction_ocdid = run.jurisdiction_ocdid
                WHERE run.kind = %(kind)s AND issue.issue_type = %(issue_type)s AND issue.status = %(pending)s
                  AND jurisdictions.state = %(state)s AND jurisdictions.status = 'active'
                ORDER BY run.jurisdiction_ocdid, issue.created_at DESC
            )
            SELECT jurisdiction_ocdid, name, data, COUNT(*) OVER()
            FROM newest
            ORDER BY name, jurisdiction_ocdid
            LIMIT %(limit)s OFFSET %(offset)s""",
            {
                "kind": PipelineRunKind.GOVERNING_LAW_COLLECTOR,
                "issue_type": IssueType.SOURCE_BLOCKED,
                "pending": PipelineIssueStatus.PENDING,
                "state": state,
                "limit": limit,
                "offset": offset,
            },
        )
        rows = await cur.fetchall()
    total = rows[0][3] if rows else 0
    issues = [
        PendingLawIssue(jurisdiction_ocdid=row[0], jurisdiction_name=row[1], detail=MissDetail.model_validate(row[2]))
        for row in rows
    ]
    return issues, total
