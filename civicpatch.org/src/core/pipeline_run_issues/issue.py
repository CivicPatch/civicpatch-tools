from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from shared.utils.run_reports import (
    CostCapDetail,
    FailureDetail,
    IssueDetail,
    MissDetail,
    NavigationFailureDetail,
    NoDetail,
    Shortfall,
)
from shared.utils.statuses import PipelineIssueType, PipelineRunErrorType

MISMATCHED_DETAIL = "{issue_type} was reported with a detail that is not its own"


class PipelineErrorIssue(BaseModel):
    issue_type: Literal[PipelineIssueType.PIPELINE_ERROR] = PipelineIssueType.PIPELINE_ERROR
    data: FailureDetail


class GoverningLawMissIssue(BaseModel):
    """Pipeline 1 or 2 missed the law; pipeline 3's `source_blocked` is the roster kept out by robots.txt."""

    issue_type: Literal[PipelineIssueType.GOVERNING_LAW_NOT_FOUND, PipelineIssueType.SOURCE_BLOCKED]
    data: MissDetail


class NavigationErrorIssue(BaseModel):
    issue_type: Literal[PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR] = PipelineRunErrorType.DOMAIN_NAVIGATION_ERROR
    data: NavigationFailureDetail


class ShortfallIssue(BaseModel):
    issue_type: Literal[PipelineIssueType.FEWER_THAN_EXPECTED] = PipelineIssueType.FEWER_THAN_EXPECTED
    data: Shortfall


class CostCapIssue(BaseModel):
    issue_type: Literal[PipelineIssueType.COST_CAP_REACHED] = PipelineIssueType.COST_CAP_REACHED
    # No detail on rows pipeline 3 filed before it reported its cap.
    data: Union[CostCapDetail, NoDetail]


class NoDetailIssue(BaseModel):
    issue_type: Literal[
        PipelineRunErrorType.NO_ROSTER_FOUND,
        PipelineRunErrorType.DOMAIN_INACTIVE,
        PipelineIssueType.NO_GOVERNING_LAW,
    ]
    data: NoDetail = NoDetail()


Issue = Annotated[
    Union[PipelineErrorIssue, GoverningLawMissIssue, NavigationErrorIssue, ShortfallIssue, CostCapIssue, NoDetailIssue],
    Field(discriminator="issue_type"),
]
ISSUE_ADAPTER: TypeAdapter[Issue] = TypeAdapter(Issue)


def issue_of(issue_type: PipelineIssueType | PipelineRunErrorType, detail: Optional[IssueDetail]) -> Issue:
    """A type and a detail that arrived apart, as one issue; a detail that is not its type's is filed as a
    pipeline error that says so, rather than lost."""
    data = detail.model_dump(mode="json") if detail else {}
    try:
        return ISSUE_ADAPTER.validate_python({"issue_type": issue_type, "data": data})
    except ValidationError:
        last_seen = detail.last_seen if detail else None
        return PipelineErrorIssue(data=FailureDetail(error=MISMATCHED_DETAIL.format(issue_type=issue_type), last_seen=last_seen))
