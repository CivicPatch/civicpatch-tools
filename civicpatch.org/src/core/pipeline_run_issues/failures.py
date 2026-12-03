"""The issue any run files when it ended in error, whatever its kind."""

from typing import Optional

from shared.utils.run_reports import ErrorDetail, FailureDetail, LastSeen, NoDetail, RunFailure, RunOutcome
from shared.utils.statuses import RUN_LEVEL_ISSUE_TYPES, PipelineIssueType, PipelineRunErrorType, PipelineRunStatus
from .issue import Issue, PipelineErrorIssue, issue_of


UNKNOWN_FAILURE = "the run ended in error without saying why"


def crash_issue(failure: Optional[RunFailure]) -> Optional[Issue]:
    """A step that raised, as the engine recorded it. People collector reports from SEND_ERROR,
    before its context says ERROR, so this reads the failure alone; None when nothing raised."""
    if failure is None:
        return None
    return PipelineErrorIssue(data=FailureDetail(error=failure.error, failed_state=failure.failed_state))


def unknown_failure_issue() -> Issue:
    return PipelineErrorIssue(data=FailureDetail(error=UNKNOWN_FAILURE))


def failure_issue(outcome: RunOutcome) -> Optional[Issue]:
    """A run that ended in error files `pipeline_error`, whatever its kind; nothing else it reports
    can be trusted then."""
    if outcome.current_state != PipelineRunStatus.ERROR:
        return None
    crash = crash_issue(outcome.failure)
    if crash is not None:
        return crash
    return unknown_failure_issue()


def run_level_type(error_type: Optional[str]) -> PipelineIssueType | PipelineRunErrorType | None:
    """A raw exception string once became an issue type: an error step is filed as itself only if it is one."""
    return next((known for known in RUN_LEVEL_ISSUE_TYPES if known == error_type), None)


def reported_failure_issue(failure: Optional[RunFailure], error_step: Optional[str], error_detail: Optional[ErrorDetail]) -> Issue:
    """People collector's error path: the engine's crash wins over any error step the context also has."""
    crash = crash_issue(failure)
    if crash is not None:
        return crash
    known = run_level_type(error_step)
    if known is not None:
        return issue_of(known, error_detail)
    failure_detail = error_detail if isinstance(error_detail, FailureDetail) else FailureDetail(error=UNKNOWN_FAILURE)
    return PipelineErrorIssue(data=failure_detail.model_copy(update={"reported_error_step": error_step}))


def settled_run_issue(error_type: str, error_detail: Optional[ErrorDetail], last_seen: Optional[LastSeen]) -> Issue:
    """A run that reached no report: the workflow settled it, with the last status it was seen in."""
    issue_type = run_level_type(error_type) or PipelineIssueType.PIPELINE_ERROR
    if error_detail is None and issue_type == PipelineIssueType.PIPELINE_ERROR:
        return PipelineErrorIssue(data=FailureDetail(error=UNKNOWN_FAILURE, last_seen=last_seen))
    detail = error_detail.model_copy(update={"last_seen": last_seen}) if error_detail else NoDetail(last_seen=last_seen)
    return issue_of(issue_type, detail)
