"""The pipeline is a separate service naming an issue type across a wire."""

from unittest.mock import AsyncMock, patch

import pytest
from core.pipeline_run_issues.failures import UNKNOWN_FAILURE
from core.pipeline_run_issues.issue import PipelineErrorIssue
from services.people_collector import _record_pipeline_error
from shared.utils.run_reports import FailureDetail
from shared.utils.statuses import PipelineIssueType, PipelineRunErrorType

pytestmark = pytest.mark.unit

_RUN = "run-1"


def _context(**data):
    return {"data": data}


async def _file(**data):
    with patch(
        "services.people_collector.upsert_issue", new_callable=AsyncMock
    ) as upsert:
        await _record_pipeline_error(_RUN, _context(**data))
    run_id, issue = upsert.await_args.args
    return run_id, issue


@pytest.mark.asyncio
async def test_a_recognised_error_type_is_filed_as_itself():
    roster_miss = {"missing": "roster", "tried": [], "skipped_urls": []}
    run_id, issue = await _file(error_step=PipelineRunErrorType.NO_ROSTER_FOUND, error_detail=roster_miss)
    assert (run_id, issue.issue_type) == (_RUN, PipelineRunErrorType.NO_ROSTER_FOUND)


@pytest.mark.asyncio
async def test_no_error_type_falls_back_to_pipeline_error():
    """The pipeline never sets `pipeline_error` itself; the server applies it."""
    _, issue = await _file()
    assert issue.issue_type == PipelineIssueType.PIPELINE_ERROR


@pytest.mark.asyncio
async def test_an_exception_message_does_not_become_an_issue_type():
    """`issue_type` is half of a UNIQUE constraint, so a raw message mints a new kind of issue
    per distinct string — `OPEN_ROUTER_TOKEN is not set` was one of them."""
    _, issue = await _file(error_step="OPEN_ROUTER_TOKEN is not set")
    assert issue == PipelineErrorIssue(data=FailureDetail(error=UNKNOWN_FAILURE, reported_error_step="OPEN_ROUTER_TOKEN is not set"))


@pytest.mark.asyncio
async def test_the_original_detail_is_kept_alongside_the_rejected_type():
    _, issue = await _file(
        error_step="boom", error_detail={"error": "ValueError: boom"}
    )
    assert issue.data == FailureDetail(error="ValueError: boom", reported_error_step="boom")


@pytest.mark.asyncio
async def test_a_crash_the_engine_caught_is_filed_with_its_message_and_state():
    """People collector's own catch used to copy the message into `error_detail`; the engine's
    `failure` now carries it, and wins over any `error_step` the context also has."""
    with patch(
        "services.people_collector.upsert_issue", new_callable=AsyncMock
    ) as upsert:
        await _record_pipeline_error(
            _RUN,
            {
                "failure": {"failed_state": "CRAWL_PAGE", "error": "ValueError: boom"},
                "data": {"error_step": PipelineRunErrorType.NO_ROSTER_FOUND},
            },
        )
    assert upsert.await_args.args == (
        _RUN,
        PipelineErrorIssue(data=FailureDetail(error="ValueError: boom", failed_state="CRAWL_PAGE")),
    )


@pytest.mark.asyncio
async def test_a_run_that_says_nothing_reads_like_the_other_pipelines():
    _, issue = await _file()
    assert issue.data == FailureDetail(error=UNKNOWN_FAILURE)
