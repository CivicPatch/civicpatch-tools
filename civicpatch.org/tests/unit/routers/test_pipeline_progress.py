"""`/by_jurisdiction` and `/flow`: the query string reaches the services as a filter, and the shapes hold."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.auth import get_optional_user
from routers.api import pipeline_progress
from schemas.common import Identity, UserRole
from schemas.jurisdiction_pipelines import PipelineFlow, PipelineOutcome
from shared.utils.statuses import PipelineRunKind

CONTRIBUTOR = Identity(
    type="cookie",
    provider="supabase",
    provider_user_id="test-user",
    email="test@civicpatch.org",
    role=UserRole.CONTRIBUTORS.value,
    user_id="user-id-123",
)


def _client() -> TestClient:
    app = FastAPI()
    app.dependency_overrides[get_optional_user] = lambda: CONTRIBUTOR
    app.include_router(pipeline_progress.get_router(), prefix="/pipeline_runs")
    return TestClient(app)


def _asked(path: str):
    with patch.object(pipeline_progress, "get_jurisdiction_pipelines_page", AsyncMock(return_value=([], 0))) as page:
        response = _client().get(path)
    assert response.status_code == 200
    return page.call_args.args[0], response.json()


@pytest.mark.unit
def test_no_filter_picks_every_outcome_and_issue_type():
    picked, body = _asked("/pipeline_runs/by_jurisdiction")
    assert (picked.running, picked.outcomes, picked.issue_types) == (False, frozenset(), frozenset())
    assert body["data"] == [] and body["total_pages"] == 1


@pytest.mark.unit
def test_every_filter_reaches_the_service():
    picked, _ = _asked(
        "/pipeline_runs/by_jurisdiction?state_code=wa&q=ced&outcome=failed&outcome=warning"
        "&pipeline=organizations_collector&issue_type=cost_cap_reached&issue_type=pipeline_error"
    )
    assert picked.running is False
    assert picked.outcomes == {PipelineOutcome.FAILED, PipelineOutcome.WARNING}
    assert (picked.state_code, picked.name_query) == ("wa", "ced")
    assert picked.pipeline == PipelineRunKind.ORGANIZATIONS_COLLECTOR
    assert picked.issue_types == {"cost_cap_reached", "pipeline_error"}


@pytest.mark.unit
def test_a_jurisdiction_pick_reaches_the_service():
    ocdid = "ocd-jurisdiction/country:us/state:wa/place:buckley/government"
    picked, _ = _asked(f"/pipeline_runs/by_jurisdiction?jurisdiction_ocdid={ocdid}")
    assert picked.jurisdiction_ocdid == ocdid


@pytest.mark.unit
def test_running_with_a_step():
    picked, _ = _asked("/pipeline_runs/by_jurisdiction?running=true&pipeline=people_collector&step=CRAWL_PAGE")
    assert (picked.running, picked.step) == (True, "CRAWL_PAGE")


@pytest.mark.unit
def test_an_unknown_outcome_is_refused():
    with patch.object(pipeline_progress, "get_jurisdiction_pipelines_page", AsyncMock(return_value=([], 0))):
        assert _client().get("/pipeline_runs/by_jurisdiction?outcome=blocked").status_code == 422


@pytest.mark.unit
def test_flow_puts_never_run_beside_the_steps():
    flow = PipelineFlow(steps=[], never_run=7)
    with patch.object(pipeline_progress, "get_pipeline_flow", AsyncMock(return_value=flow)):
        response = _client().get("/pipeline_runs/flow")
    assert response.json() == {"data": [], "never_run": 7}
