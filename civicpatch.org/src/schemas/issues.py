from typing import Literal, Optional, Union

from core.pipeline_run_issues.issue import Issue
from pydantic import BaseModel
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineIssueStatus, PipelineRunKind


class UserReportedDetail(BaseModel):
    title: str
    body: str
    github_issue_url: str
    github_issue_number: int
    reported_by_user_id: str


class UserReportedIssue(BaseModel):
    issue_type: Literal[IssueType.USER_REPORTED] = IssueType.USER_REPORTED
    data: UserReportedDetail


class IssueJurisdiction(BaseModel):
    jurisdiction_ocdid: str
    name: str
    state: str


class IssueRow(BaseModel):
    id: str
    status: PipelineIssueStatus
    resolved_at: Optional[str]
    created_at: Optional[str]
    is_flagged: bool
    states: list[str]
    jurisdictions: list[IssueJurisdiction]
    changeset_id: Optional[str]


class RunIssueRow(IssueRow):
    pipeline_run_id: str
    pipeline_kind: PipelineRunKind
    issue: Issue


class ChangesetIssueRow(IssueRow):
    issue: UserReportedIssue


class IssuesPage(BaseModel):
    data: Union[list[RunIssueRow], list[ChangesetIssueRow]]
    total: int
