"""How long each pipeline's run may take, and the issue a workflow files when it settles a failed run. Every
other time limit on a run is derived from `TIME_CAPS`, so none can drift from it."""

from datetime import timedelta

from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind
from temporalio.exceptions import ActivityError, TimeoutError, TimeoutType

# Every kind starts at the collectors' existing cap until run durations set each (plans/research/time-cap/).
_STARTING_CAP = timedelta(minutes=30)
TIME_CAPS: dict[PipelineRunKind, timedelta] = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: _STARTING_CAP,
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: _STARTING_CAP,
    PipelineRunKind.PEOPLE_COLLECTOR: _STARTING_CAP,
}
# Room after the watch gives up for the workflow to cancel the run and settle it.
SETTLE_MARGIN = timedelta(minutes=5)
SECONDS_PER_MINUTE = 60


def execution_timeout(kind: PipelineRunKind) -> timedelta:
    return TIME_CAPS[kind] + SETTLE_MARGIN


def stale_after() -> timedelta:
    """Past the longest workflow: a run still unfinished then has no workflow left to settle it."""
    return max(TIME_CAPS.values()) + SETTLE_MARGIN


def settled_error(failed: BaseException, kind: PipelineRunKind) -> tuple[IssueType, dict[str, object]]:
    """The issue type and detail a workflow sends with the ERROR it settles a run with: the run uploads no report."""
    cause = failed.cause if isinstance(failed, ActivityError) else None
    if isinstance(cause, TimeoutError) and cause.type == TimeoutType.SCHEDULE_TO_CLOSE:
        return IssueType.TIME_CAP_REACHED, {"cap_minutes": int(TIME_CAPS[kind].total_seconds()) // SECONDS_PER_MINUTE}
    return IssueType.PIPELINE_ERROR, {"error": str(failed)}
