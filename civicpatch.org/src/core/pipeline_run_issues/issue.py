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
    TimeCapDetail,
    UnverifiedMarksDetail,
)
from shared.utils.issue_types import IssueType

MISMATCHED_DETAIL = "{issue_type} was reported with a detail that is not its own"


class PipelineErrorIssue(BaseModel):
    issue_type: Literal[IssueType.PIPELINE_ERROR] = IssueType.PIPELINE_ERROR
    data: FailureDetail


class LawMissIssue(BaseModel):
    issue_type: Literal[IssueType.GOVERNING_LAW_NOT_FOUND] = IssueType.GOVERNING_LAW_NOT_FOUND
    data: MissDetail


class SourceBlockedIssue(BaseModel):
    """Pipeline 1 kept from the law, pipeline 3 from the roster."""

    issue_type: Literal[IssueType.SOURCE_BLOCKED] = IssueType.SOURCE_BLOCKED
    data: MissDetail


class QuoteMissIssue(BaseModel):
    issue_type: Literal[IssueType.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND] = IssueType.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND
    data: UnverifiedMarksDetail


class NoDetailIssue(BaseModel):
    issue_type: Literal[IssueType.NO_GOVERNING_LAW]
    data: NoDetail = NoDetail()


class CostCapIssue(BaseModel):
    issue_type: Literal[IssueType.COST_CAP_REACHED] = IssueType.COST_CAP_REACHED
    # No detail on rows pipeline 3 filed before it reported its cap.
    data: Union[CostCapDetail, NoDetail]


class TimeCapIssue(BaseModel):
    issue_type: Literal[IssueType.TIME_CAP_REACHED] = IssueType.TIME_CAP_REACHED
    data: TimeCapDetail


class RosterMissIssue(BaseModel):
    issue_type: Literal[IssueType.NO_ROSTER_FOUND, IssueType.DOMAIN_INACTIVE]
    data: MissDetail


class NavigationErrorIssue(BaseModel):
    issue_type: Literal[IssueType.DOMAIN_NAVIGATION_ERROR] = IssueType.DOMAIN_NAVIGATION_ERROR
    data: NavigationFailureDetail


class ShortfallIssue(BaseModel):
    issue_type: Literal[IssueType.FEWER_THAN_EXPECTED] = IssueType.FEWER_THAN_EXPECTED
    data: Shortfall


Issue = Annotated[
    Union[
        PipelineErrorIssue,
        LawMissIssue,
        SourceBlockedIssue,
        QuoteMissIssue,
        NoDetailIssue,
        CostCapIssue,
        TimeCapIssue,
        RosterMissIssue,
        NavigationErrorIssue,
        ShortfallIssue,
    ],
    Field(discriminator="issue_type"),
]
ISSUE_ADAPTER: TypeAdapter[Issue] = TypeAdapter(Issue)


def issue_of(issue_type: IssueType, detail: Optional[IssueDetail]) -> Issue:
    """A type and a detail that arrived apart, as one issue; a detail that is not its type's is filed as a
    pipeline error that says so, rather than lost."""
    data = detail.model_dump(mode="json") if detail else {}
    try:
        return ISSUE_ADAPTER.validate_python({"issue_type": issue_type, "data": data})
    except ValidationError:
        last_seen = detail.last_seen if detail else None
        return PipelineErrorIssue(data=FailureDetail(error=MISMATCHED_DETAIL.format(issue_type=issue_type), last_seen=last_seen))
