"""Route contract for the run calendar: who may read it and the query-string bounds. The SQL is
integration-tested."""

from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.auth import get_optional_user
from routers.api import pipeline_run_summaries as runs_router
from schemas.common import Identity, UserRole
from schemas.pipeline_run_summaries import RunCalendarDay, RunDayPage
from shared.utils.statuses import PipelineRunKind

pytestmark = pytest.mark.unit


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(runs_router.get_router(), prefix="/runs")
    return TestClient(app)


def _as(client, role):
    client.app.dependency_overrides[get_optional_user] = lambda: Identity(
        type="session", provider="github", provider_user_id="u1", email="u@x.com", role=role, user_id="user-1"
    )


@pytest.mark.parametrize("role", [UserRole.DEFAULT, UserRole.CONTRIBUTORS, UserRole.MAINTAINERS])
def test_anyone_signed_in_may_read_a_months_runs(client, role):
    _as(client, role)
    day = RunCalendarDay(day=date(2026, 12, 3), kind=PipelineRunKind.PEOPLE_COLLECTOR, runs=4)
    with patch.object(runs_router.db, "get_run_calendar", new=AsyncMock(return_value=[day])):
        response = client.get("/runs/calendar?month=2026-12")

    assert response.status_code == 200, response.text
    assert response.json() == {"data": [{"day": "2026-12-03", "kind": "people_collector", "runs": 4}]}


def test_a_signed_out_visitor_is_refused(client):
    client.app.dependency_overrides[get_optional_user] = lambda: None
    assert client.get("/runs/calendar?month=2026-12").status_code in (401, 403)
    assert client.get("/runs/days/2026-12-03").status_code in (401, 403)


def test_a_malformed_month_is_refused_before_it_reaches_sql(client):
    _as(client, UserRole.DEFAULT)
    assert client.get("/runs/calendar?month=2026-13").status_code == 422


def test_a_day_page_is_bounded(client):
    _as(client, UserRole.DEFAULT)
    with patch.object(runs_router.db, "get_run_day", new=AsyncMock(return_value=RunDayPage(total=0, rows=[]))):
        assert client.get("/runs/days/2026-12-03?limit=25&offset=25").status_code == 200
    assert client.get(f"/runs/days/2026-12-03?limit={runs_router.MAX_DAY_PAGE + 1}").status_code == 422
