"""A collector run's upload: its costs recorded, its issue filed, its temp dir removed. The database
is patched at the service boundary; the zip is real."""

import json
import os
import tempfile
import zipfile
from unittest.mock import AsyncMock, patch

import pytest
from core.pipeline_run_issues import NO_LAW_NEEDS
from core.pipeline_run_issues.issue import NoDetailIssue, QuoteMissIssue
from shared.schemas import LawKind
from shared.utils.issue_types import IssueType
from shared.utils.statuses import PipelineRunKind

from services.pipeline_run_submissions import COSTS_FILE, CONTEXT_FILE, handle_pipeline_run_submission

pytestmark = pytest.mark.unit

MODULE = "services.pipeline_run_submissions"
_RUN_ID = "run-1"
_CALL = {"prompt_name": "p2_role", "gateway": "openrouter", "model": "deepseek/deepseek-v4-flash", "input_tokens": 10, "output_tokens": 5}


def _upload(context_data: dict) -> tuple[str, str]:
    temp_dir = tempfile.mkdtemp()
    zip_path = os.path.join(temp_dir, "run.zip")
    with zipfile.ZipFile(zip_path, "w") as zipf:
        zipf.writestr(CONTEXT_FILE, json.dumps({"pipeline_run_id": _RUN_ID, "current_state": "SUCCESS", "data": context_data}))
        zipf.writestr(COSTS_FILE, json.dumps({"llm_costs": [_CALL]}))
    return zip_path, temp_dir


@pytest.mark.asyncio
async def test_a_collector_upload_records_its_costs_files_its_issue_and_leaves_no_temp_dir():
    zip_path, temp_dir = _upload({"input_hash": None})

    with patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=1)) as record, patch(f"{MODULE}.upsert_issue", new=AsyncMock()) as upsert:
        await handle_pipeline_run_submission(PipelineRunKind.ORGANIZATIONS_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    record.assert_awaited_once_with(_RUN_ID, [_CALL])
    upsert.assert_awaited_once_with(_RUN_ID, NoDetailIssue(issue_type=IssueType.NO_GOVERNING_LAW))
    assert not os.path.exists(temp_dir)


@pytest.mark.asyncio
async def test_a_run_with_no_issue_records_its_costs_and_files_nothing():
    zip_path, temp_dir = _upload({"input_hash": "7c21", "stopped_at_cost_cap": False})

    with patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=1)) as record, patch(f"{MODULE}.upsert_issue", new=AsyncMock()) as upsert:
        await handle_pipeline_run_submission(PipelineRunKind.ORGANIZATIONS_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    record.assert_awaited_once()
    upsert.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_pipeline_1_upload_records_the_law_versions_it_read():
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"]})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=1)),
        patch(f"{MODULE}._law_needs", new=AsyncMock(return_value=NO_LAW_NEEDS)),
        patch(f"{MODULE}.record_law_versions_read", new=AsyncMock()) as record_read,
        patch(f"{MODULE}.upsert_issue", new=AsyncMock()),
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    record_read.assert_awaited_once_with(_RUN_ID, ["v1"])


@pytest.mark.asyncio
async def test_a_clean_pipeline_1_run_files_no_issue():
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"]})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=1)),
        patch(f"{MODULE}._law_needs", new=AsyncMock(return_value=NO_LAW_NEEDS)),
        patch(f"{MODULE}.record_law_versions_read", new=AsyncMock()),
        patch(f"{MODULE}.upsert_issue", new=AsyncMock()) as upsert,
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    upsert.assert_not_awaited()


@pytest.mark.asyncio
async def test_an_unreadable_upload_is_logged_and_its_temp_dir_still_removed():
    temp_dir = tempfile.mkdtemp()
    zip_path = os.path.join(temp_dir, "run.zip")
    with open(zip_path, "w") as broken:
        broken.write("not a zip")

    with patch(f"{MODULE}.record_calls", new=AsyncMock()) as record:
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    record.assert_not_awaited()
    assert not os.path.exists(temp_dir)


@pytest.mark.asyncio
async def test_a_pipeline_1_run_whose_reads_cannot_be_recorded_still_records_its_costs_and_issue():
    refused = [{"url": "https://x.gov/c", "reason": "refused"}]
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"], "tried": refused, "uncollected": refused})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=1)) as record,
        patch(f"{MODULE}._law_needs", new=AsyncMock(return_value=NO_LAW_NEEDS)),
        patch(f"{MODULE}._versions_to_record", new=AsyncMock(side_effect=RuntimeError("db down"))),
        patch(f"{MODULE}.upsert_issue", new=AsyncMock()) as upsert,
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    record.assert_awaited_once()
    upsert.assert_awaited_once()


@pytest.mark.asyncio
async def test_a_pipeline_1_run_that_found_a_law_saves_it_on_its_place():
    charter = {"kind": "charter", "url": "https://ecode360.com/9"}
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"], "found_laws": [charter]})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=0)),
        patch(f"{MODULE}._law_needs", new=AsyncMock(return_value=NO_LAW_NEEDS)),
        patch(f"{MODULE}._run_jurisdiction", new=AsyncMock(return_value="ocd-jurisdiction/x")),
        patch(f"{MODULE}.laws_service.add_found_laws", new=AsyncMock(return_value=[])) as add,
        patch(f"{MODULE}.record_law_versions_read", new=AsyncMock()),
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    add.assert_awaited_once()
    assert [law.url for law in add.await_args.args[1]] == ["https://ecode360.com/9"]


@pytest.mark.asyncio
async def test_a_pipeline_1_run_whose_required_laws_could_not_be_read_still_files_its_issue():
    refused = [{"url": "https://x.gov/c", "reason": "refused"}]
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"], "tried": refused, "uncollected": refused})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=0)),
        patch(f"{MODULE}._law_needs", new=AsyncMock(side_effect=RuntimeError("db down"))),
        patch(f"{MODULE}.upsert_issue", new=AsyncMock()) as upsert,
        patch(f"{MODULE}._versions_to_record", new=AsyncMock(return_value=[])),
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    [_, issue] = upsert.await_args.args
    assert issue.data.missing_kinds == []


@pytest.mark.asyncio
async def test_a_pipeline_1_run_whose_issue_could_not_be_filed_still_records_its_law_versions():
    refused = [{"url": "https://x.gov/c", "reason": "refused"}]
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"], "tried": refused, "uncollected": refused})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=0)),
        patch(f"{MODULE}._law_needs", new=AsyncMock(return_value=NO_LAW_NEEDS)),
        patch(f"{MODULE}.upsert_issue", new=AsyncMock(side_effect=RuntimeError("db down"))),
        patch(f"{MODULE}._versions_to_record", new=AsyncMock(return_value=["v1"])),
        patch(f"{MODULE}.record_law_versions_read", new=AsyncMock()) as record_versions,
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    record_versions.assert_awaited_once_with(_RUN_ID, ["v1"])


@pytest.mark.asyncio
async def test_a_pipeline_1_run_with_a_quote_not_found_files_it():
    mark = {"title": "Title III", "chapter": "41", "source_url": "https://x.gov/41", "quote": "The mayor"}
    zip_path, temp_dir = _upload({"law_version_ids": ["v1"], "unverified_marks": [mark]})

    with (
        patch(f"{MODULE}.record_calls", new=AsyncMock(return_value=0)),
        patch(f"{MODULE}._law_needs", new=AsyncMock(return_value=NO_LAW_NEEDS)),
        patch(f"{MODULE}.upsert_issue", new=AsyncMock()) as upsert,
        patch(f"{MODULE}._versions_to_record", new=AsyncMock(return_value=[])),
    ):
        await handle_pipeline_run_submission(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _RUN_ID, zip_path, temp_dir)

    [_, issue] = upsert.await_args.args
    assert isinstance(issue, QuoteMissIssue)
    assert issue.data.unverified_marks[0].chapter == "41"
