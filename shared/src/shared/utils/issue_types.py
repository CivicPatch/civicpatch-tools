from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .statuses import PipelineRunKind


class IssueType(StrEnum):
    # Any run
    # The run errored, or timed out and was expired: the default when a run has no more specific error_step.
    PIPELINE_ERROR = "pipeline_error"

    # Pipeline 1, governing law
    # No charter confirmed where one is possible, or no page at all. The run still succeeds with what it
    # stored; the detail lists every url tried and why. Pipeline 2 files it too, for a stored charter no post quotes.
    GOVERNING_LAW_NOT_FOUND = "governing_law_not_found"
    # The same miss where a host refused us, challenged us or robots.txt kept us out, so the source may be there.
    SOURCE_BLOCKED = "source_blocked"
    FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND = "form_of_government_quote_not_found"

    # Pipeline 2, organizations
    # No law to read: pipeline 1 has stored none for the place.
    NO_GOVERNING_LAW = "no_governing_law"
    # The run stopped at its spend ceiling, so the proposal is partial. Pipeline 3 files it too.
    COST_CAP_REACHED = "cost_cap_reached"
    # The run passed its pipeline's time cap; the workflow settled it, since such a run uploads no report.
    TIME_CAP_REACHED = "time_cap_reached"

    # Pipeline 3, people
    # Not a fault in the source: the domain resolved and the pages read, there was no roster to find.
    NO_ROSTER_FOUND = "no_roster_found"
    DOMAIN_INACTIVE = "domain_inactive"
    # Domain resolved but navigation failed (timeout, DNS failure, HTTP error, etc.)
    DOMAIN_NAVIGATION_ERROR = "domain_navigation_error"
    # Fewer people than the roster we hold (or research named) led it to expect, beyond the crawler's tolerance.
    FEWER_THAN_EXPECTED = "fewer_than_expected"

    # Reviewer, from the review page; same lifecycle, including scrape-candidate exclusion while pending.
    USER_REPORTED = "user_reported"


class IssueHangsOn(StrEnum):
    RUN = "run"
    CHANGESET = "changeset"


Reviewer = Literal["reviewer"]
REVIEWER: Reviewer = "reviewer"


class IssueTypeInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    filed_by: frozenset[PipelineRunKind] | Reviewer
    hangs_on: IssueHangsOn


_PIPELINE_1 = PipelineRunKind.GOVERNING_LAW_COLLECTOR
_PIPELINE_2 = PipelineRunKind.ORGANIZATIONS_COLLECTOR
_PIPELINE_3 = PipelineRunKind.PEOPLE_COLLECTOR

ISSUE_TYPES: dict[IssueType, IssueTypeInfo] = {
    IssueType.PIPELINE_ERROR: IssueTypeInfo(filed_by=frozenset(PipelineRunKind), hangs_on=IssueHangsOn.RUN),
    IssueType.GOVERNING_LAW_NOT_FOUND: IssueTypeInfo(filed_by=frozenset({_PIPELINE_1, _PIPELINE_2}), hangs_on=IssueHangsOn.RUN),
    IssueType.SOURCE_BLOCKED: IssueTypeInfo(filed_by=frozenset({_PIPELINE_1, _PIPELINE_3}), hangs_on=IssueHangsOn.RUN),
    IssueType.FORM_OF_GOVERNMENT_QUOTE_NOT_FOUND: IssueTypeInfo(filed_by=frozenset({_PIPELINE_1}), hangs_on=IssueHangsOn.RUN),
    IssueType.NO_GOVERNING_LAW: IssueTypeInfo(filed_by=frozenset({_PIPELINE_2}), hangs_on=IssueHangsOn.RUN),
    IssueType.COST_CAP_REACHED: IssueTypeInfo(filed_by=frozenset({_PIPELINE_2, _PIPELINE_3}), hangs_on=IssueHangsOn.CHANGESET),
    IssueType.TIME_CAP_REACHED: IssueTypeInfo(filed_by=frozenset(PipelineRunKind), hangs_on=IssueHangsOn.RUN),
    IssueType.NO_ROSTER_FOUND: IssueTypeInfo(filed_by=frozenset({_PIPELINE_3}), hangs_on=IssueHangsOn.RUN),
    IssueType.DOMAIN_INACTIVE: IssueTypeInfo(filed_by=frozenset({_PIPELINE_3}), hangs_on=IssueHangsOn.RUN),
    IssueType.DOMAIN_NAVIGATION_ERROR: IssueTypeInfo(filed_by=frozenset({_PIPELINE_3}), hangs_on=IssueHangsOn.RUN),
    IssueType.FEWER_THAN_EXPECTED: IssueTypeInfo(filed_by=frozenset({_PIPELINE_3}), hangs_on=IssueHangsOn.CHANGESET),
    IssueType.USER_REPORTED: IssueTypeInfo(filed_by=REVIEWER, hangs_on=IssueHangsOn.CHANGESET),
}

# Both what cp.org accepts from a pipeline as error_step and what the issues endpoint treats as run-shaped;
# those two drifting is how a raw exception string became an issue type.
RUN_LEVEL_ISSUE_TYPES = frozenset(issue_type for issue_type, info in ISSUE_TYPES.items() if info.hangs_on == IssueHangsOn.RUN)
