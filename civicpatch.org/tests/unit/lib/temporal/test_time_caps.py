import pytest
from temporalio.exceptions import ActivityError, ApplicationError, RetryState, TimeoutError, TimeoutType

from lib.temporal.time_caps import SETTLE_MARGIN, TIME_CAPS, execution_timeout, settled_error, stale_after
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind

pytestmark = pytest.mark.unit


def _watch_failed(cause: Exception) -> ActivityError:
    failed = ActivityError(
        "Activity task failed", scheduled_event_id=1, started_event_id=2, identity="worker",
        activity_type="poll_pipeline_run_status", activity_id="1", retry_state=RetryState.TIMEOUT,
    )
    failed.__cause__ = cause
    return failed


def test_every_pipeline_has_a_cap_and_its_workflow_outlives_it_by_the_settle_margin():
    for kind in PipelineRunKind:
        assert execution_timeout(kind) == TIME_CAPS[kind] + SETTLE_MARGIN


def test_the_sweep_waits_out_every_workflow():
    for kind in PipelineRunKind:
        assert stale_after() >= execution_timeout(kind)


def test_a_watch_past_the_cap_files_the_cap_in_minutes():
    past_cap = _watch_failed(TimeoutError("timed out", type=TimeoutType.SCHEDULE_TO_CLOSE, last_heartbeat_details=[]))

    assert settled_error(past_cap, PipelineRunKind.PEOPLE_COLLECTOR) == (
        IssueType.TIME_CAP_REACHED,
        {"cap_minutes": int(TIME_CAPS[PipelineRunKind.PEOPLE_COLLECTOR].total_seconds()) // 60},
    )


@pytest.mark.parametrize(
    "failed",
    [
        _watch_failed(TimeoutError("timed out", type=TimeoutType.HEARTBEAT, last_heartbeat_details=[])),
        _watch_failed(ApplicationError("reported nothing new", non_retryable=True)),
        RuntimeError("pipelines server unreachable"),
    ],
)
def test_any_other_failure_is_a_pipeline_error_saying_what_raised(failed: Exception):
    issue_type, detail = settled_error(failed, PipelineRunKind.GOVERNING_LAW_COLLECTOR)

    assert (issue_type, detail) == (IssueType.PIPELINE_ERROR, {"error": str(failed)})
