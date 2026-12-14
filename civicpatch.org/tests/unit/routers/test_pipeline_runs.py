from datetime import datetime, timezone

import pytest
from core.organization_derivation import NOTHING_RESOLVED
from shared.schemas import (
    GoverningLawOrganizations,
    GoverningLawOrganizationsExtras,
    GoverningLawPost,
    LawKind,
    PublishedSourcePage,
    QuoteScope,
    Source,
    SourceExtras,
)
from shared.utils.run_reports import Shortfall
from shared.utils.statuses import DismissalReason, PipelineIssueStatus, PipelineRunKind
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from core.pipeline_run_issues.issue import ShortfallIssue
from core.spend_limits import Cap
from schemas.common import Identity, UserRole
from schemas.issues import RunIssueRow
from shared.schemas import CollectedLaw
from lib.auth import get_optional_user
from routers.api import pipeline_runs as pipeline_runs_router
from routers.api.pipeline_runs import USE_CACHE_ARGUMENT
import services.extras_organizations as extras_organizations_service
import services.governing_law as governing_law_service
from services.governing_law import CollectorConfig

MOCK_IDENTITY = Identity(
    # An admin person: the service key no longer passes every route.
    type="cookie",
    provider="supabase",
    provider_user_id="test-user",
    email="test@civicpatch.org",
    role=UserRole.ADMINS.value,
    user_id="user-id-123",
)

TEST_CHANGESET_ID = "test-request-id-123"


SERVICE_IDENTITY = Identity(
    type="service_api_key",
    provider="system",
    provider_user_id="service_api_key",
    email="service@civicpatch.org",
)


def _client_as(identity: Identity) -> TestClient:
    app = FastAPI()
    app.dependency_overrides[get_optional_user] = lambda: identity
    app.include_router(pipeline_runs_router.get_router(None), prefix="/pipeline_runs")
    return TestClient(app)


@pytest.fixture
def client():
    return _client_as(MOCK_IDENTITY)


@pytest.fixture
def service_client():
    """For the SERVICE routes: only the pipeline and the worker call them."""
    return _client_as(SERVICE_IDENTITY)


@pytest.mark.unit
def test_create_job_returns_the_run_id(client):
    with patch(
        "routers.api.pipeline_runs.has_open_review",
        new_callable=AsyncMock,
        return_value=False,
    ), patch(
        "routers.api.pipeline_runs.register_run",
        new_callable=AsyncMock,
    ), patch(
        "routers.api.pipeline_runs.temporal_service.start_people_collector_workflow",
        new_callable=AsyncMock,
        return_value="people-collector-ocd-jurisdiction-country-us-state-ca-place-oakland",
    ):
        response = client.post(
            "/pipeline_runs/",
            json={"jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:ca/place:oakland"},
        )

    assert response.status_code == 200
    data = response.json()
    assert "pipeline_run_id" in data
    assert "status" in data


@pytest.mark.unit
def test_create_job_returns_500_on_temporal_error(client):
    with patch(
        "routers.api.pipeline_runs.has_open_review",
        new_callable=AsyncMock,
        return_value=False,
    ), patch(
        "routers.api.pipeline_runs.register_run",
        new_callable=AsyncMock,
    ), patch(
        "routers.api.pipeline_runs.temporal_service.start_people_collector_workflow",
        new_callable=AsyncMock,
        side_effect=Exception("Temporal unavailable"),
    ):
        response = client.post(
            "/pipeline_runs/",
            json={"jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:ca/place:oakland"},
        )

    assert response.status_code == 500


@pytest.mark.unit
def test_create_job_returns_409_when_open_pr_exists(client):
    with patch(
        "routers.api.pipeline_runs.has_open_review",
        new_callable=AsyncMock,
        return_value=True,
    ):
        response = client.post(
            "/pipeline_runs/",
            json={"jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:ca/place:oakland"},
        )

    assert response.status_code == 409


@pytest.mark.unit
def test_get_pipeline_run_status_returns_status(client):
    with patch(
        "routers.api.pipeline_runs.get_pipeline_run_status",
        new_callable=AsyncMock,
        return_value={"status": "running", "progress": 42},
    ):
        response = client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/status")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "running"
    assert data["progress"] == 42


@pytest.mark.unit
def test_get_pipeline_run_status_returns_404_when_not_found(client):
    with patch(
        "routers.api.pipeline_runs.get_pipeline_run_status",
        new_callable=AsyncMock,
        return_value=None,
    ):
        response = client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/status")

    assert response.status_code == 404


@pytest.mark.unit
def test_patch_job_status_returns_updated_status(client):
    with patch(
        "routers.api.pipeline_runs.pipeline_run_service.apply_pipeline_run_status",
        new_callable=AsyncMock,
    ):
        response = client.patch(
            f"/pipeline_runs/{TEST_CHANGESET_ID}/status",
            json={"status": "complete", "progress": 100},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "complete"
    assert data["pipeline_run_id"] == TEST_CHANGESET_ID


@pytest.mark.unit
def test_get_context_upload_url_returns_url(service_client):
    with patch(
        "routers.api.pipeline_runs.storage_service.get_presigned_put_url",
        return_value="https://storage.example.com/presigned-put",
    ):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/context/upload-url")

    assert response.status_code == 200
    assert response.json()["url"] == "https://storage.example.com/presigned-put"


@pytest.mark.unit
def test_get_context_download_url_returns_url(service_client):
    with patch(
        "routers.api.pipeline_runs.storage_service.get_presigned_url_cached",
        return_value="https://storage.example.com/presigned-get",
    ):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/context/download-url")

    assert response.status_code == 200
    assert response.json()["url"] == "https://storage.example.com/presigned-get"


@pytest.mark.unit
def test_delete_context_returns_the_run_id(service_client):
    with patch("routers.api.pipeline_runs.storage_service.delete_object"):
        response = service_client.delete(f"/pipeline_runs/{TEST_CHANGESET_ID}/context")

    assert response.status_code == 200
    assert response.json()["pipeline_run_id"] == TEST_CHANGESET_ID


@pytest.mark.unit
def test_get_issues_returns_paginated_list(client):
    with patch(
        "routers.api.pipeline_runs.get_run_issues_page",
        new_callable=AsyncMock,
        return_value=([], 0),
    ):
        response = client.get("/pipeline_runs/issues")

    assert response.status_code == 200
    data = response.json()
    assert "data" in data
    assert "total" in data


@pytest.mark.unit
def test_outcome_picks_reach_the_issue_listing_as_a_cell_filter(client):
    with patch(
        "routers.api.pipeline_runs.get_run_issues_page",
        new_callable=AsyncMock,
        return_value=([], 0),
    ) as listing:
        client.get("/pipeline_runs/issues?outcome=failed&q=ced&state_code=wa")

    cell_filter = listing.call_args.kwargs["cell_filter"]
    assert (cell_filter.outcomes, cell_filter.name_query, cell_filter.state_code) == ({"failed"}, "ced", "wa")


@pytest.mark.unit
def test_an_issue_listing_with_no_outcome_pick_is_not_narrowed(client):
    with patch(
        "routers.api.pipeline_runs.get_run_issues_page",
        new_callable=AsyncMock,
        return_value=([], 0),
    ) as listing:
        client.get("/pipeline_runs/issues")

    assert listing.call_args.kwargs["cell_filter"] is None


@pytest.mark.unit
def test_an_issue_row_nests_its_type_and_data_under_issue(client):
    row = RunIssueRow(
        id="issue-1",
        status=PipelineIssueStatus.PENDING,
        resolved_at=None,
        created_at=None,
        is_flagged=False,
        states=[],
        jurisdictions=[],
        changeset_id=None,
        pipeline_run_id="run-1",
        pipeline_kind=PipelineRunKind.PEOPLE_COLLECTOR,
        issue=ShortfallIssue(data=Shortfall(found=2, expected=5)),
    )
    with patch(
        "routers.api.pipeline_runs.get_run_issues_page",
        new_callable=AsyncMock,
        return_value=([row], 1),
    ):
        response = client.get("/pipeline_runs/issues")

    assert response.json()["data"][0]["issue"] == {
        "issue_type": "fewer_than_expected",
        "data": {"found": 2, "expected": 5, "last_seen": None},
    }


@pytest.mark.unit
def test_a_jurisdiction_pick_reaches_both_issue_listings_and_their_counts(client):
    ocdid = "ocd-jurisdiction/country:us/state:wa/place:buckley/government"
    with (
        patch("routers.api.pipeline_runs.get_run_issues_page", new_callable=AsyncMock, return_value=([], 0)) as runs,
        patch(
            "routers.api.pipeline_runs.get_changeset_issues_page", new_callable=AsyncMock, return_value=([], 0)
        ) as reported,
        patch("routers.api.pipeline_runs.get_run_issue_counts", new_callable=AsyncMock, return_value={}) as run_counts,
        patch(
            "routers.api.pipeline_runs.get_changeset_issue_counts", new_callable=AsyncMock, return_value={}
        ) as reported_counts,
    ):
        client.get("/pipeline_runs/issues", params={"jurisdiction_ocdid": ocdid})
        client.get("/pipeline_runs/issues", params={"jurisdiction_ocdid": ocdid, "kind": "changeset"})
        client.get("/pipeline_runs/issues/counts", params={"jurisdiction_ocdid": ocdid})
        client.get("/pipeline_runs/issues/counts", params={"jurisdiction_ocdid": ocdid, "kind": "changeset"})

    for mock in (runs, reported, run_counts, reported_counts):
        assert mock.call_args.kwargs["jurisdiction_ocdid"] == ocdid


@pytest.mark.unit
@pytest.mark.parametrize("role", [UserRole.MAINTAINERS, UserRole.ADMINS])
def test_a_maintainer_lists_flags_and_dismisses_issues(role):
    client = _batch_client()
    _as(client, role)
    issue = RunIssueRow(
        id="issue-1",
        status=PipelineIssueStatus.PENDING,
        resolved_at=None,
        created_at=None,
        is_flagged=False,
        states=[],
        jurisdictions=[],
        changeset_id=None,
        pipeline_run_id="run-1",
        pipeline_kind=PipelineRunKind.PEOPLE_COLLECTOR,
        issue=ShortfallIssue(data=Shortfall(found=2, expected=5)),
    )
    with (
        patch("routers.api.pipeline_runs.get_run_issues_page", new_callable=AsyncMock, return_value=([], 0)),
        patch("routers.api.pipeline_runs.get_issue_by_id", new_callable=AsyncMock, return_value=issue),
        patch("routers.api.pipeline_runs.set_issue_flagged", new_callable=AsyncMock),
        patch("routers.api.pipeline_runs.resolve_issue", new_callable=AsyncMock) as resolve,
    ):
        listed = client.get("/pipeline_runs/issues")
        flagged = client.patch("/pipeline_runs/issues/issue-1/flag", json={"is_flagged": True})
        dismissed = client.post("/pipeline_runs/issues/issue-1/dismiss")

    assert (listed.status_code, flagged.status_code, dismissed.status_code) == (200, 200, 200)
    resolve.assert_awaited_once_with("issue-1")


@pytest.mark.unit
@pytest.mark.parametrize(("role", "debug_link"), [(UserRole.MAINTAINERS, None), (UserRole.ADMINS, "signed-url")])
def test_an_issues_debug_links_go_to_admins_only(role, debug_link):
    client = _batch_client()
    _as(client, role)
    issue = RunIssueRow(
        id="issue-1",
        status=PipelineIssueStatus.PENDING,
        resolved_at=None,
        created_at=None,
        is_flagged=False,
        states=[],
        jurisdictions=[],
        changeset_id="changeset-1",
        pipeline_run_id="run-1",
        pipeline_kind=PipelineRunKind.PEOPLE_COLLECTOR,
        issue=ShortfallIssue(data=Shortfall(found=2, expected=5)),
    )
    changeset = {"changeset_id": "changeset-1", "pipeline_run_id": "run-1", "jurisdiction_ocdid": TEST_OCDID}
    with (
        patch("routers.api.pipeline_runs.get_issue_by_id", new_callable=AsyncMock, return_value=issue),
        patch(
            "routers.api.pipeline_runs.get_issue_changeset_details", new_callable=AsyncMock, return_value=[changeset]
        ),
        patch("routers.api.pipeline_runs.storage_service.get_presigned_url_cached", return_value="signed-url"),
        patch("routers.api.pipeline_runs.storage_service.get_bucket_url", return_value="signed-url"),
    ):
        response = client.get("/pipeline_runs/issues/issue-1/details")

    row = response.json()["data"][0]
    assert response.status_code == 200
    assert (row["pipeline_run_log_url"], row["pipeline_run_context_url"], row["debug_url"]) == (debug_link,) * 3


@pytest.mark.unit
@pytest.mark.parametrize("role", [UserRole.DEFAULT, UserRole.CONTRIBUTORS])
def test_issues_are_refused_below_maintainer(role):
    client = _batch_client()
    _as(client, role)
    with patch("routers.api.pipeline_runs.resolve_issue", new_callable=AsyncMock) as resolve:
        listed = client.get("/pipeline_runs/issues")
        dismissed = client.post("/pipeline_runs/issues/issue-1/dismiss")

    assert (listed.status_code, dismissed.status_code) == (403, 403)
    resolve.assert_not_awaited()


# ── POST /pipeline_runs/{changeset_id}/cancel ───────────────────────────────────

TEST_OCDID = "ocd-jurisdiction/country:us/state:wa/place:buckley/government"


# The run's id is the path parameter; the changeset it minted has its own, and that is what a
# dismissal has to name.
TEST_MINTED_CHANGESET_ID = "minted-changeset-id-456"


def _cancel_mocks(
    pipeline_run={
        "jurisdiction_ocdid": TEST_OCDID,
        "changeset_id": TEST_MINTED_CHANGESET_ID,
    },
):
    return (
        patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value=pipeline_run),
        patch("routers.api.pipeline_runs.temporal_service.cancel_workflow", new_callable=AsyncMock),
        patch("routers.api.pipeline_runs.update_pipeline_run_status", new_callable=AsyncMock),
        patch("database.users.get_user_id_by_provider", new_callable=AsyncMock, return_value="user-1"),
        patch("routers.api.pipeline_runs.dismiss_changeset", new_callable=AsyncMock),
    )


@pytest.mark.unit
def test_cancelling_before_ingest_settles_nothing():
    """It proposed nothing, so there is no changeset to dismiss — the run is simply stopped."""
    app = FastAPI()
    app.dependency_overrides[get_optional_user] = lambda: MOCK_IDENTITY
    app.include_router(pipeline_runs_router.get_router(None), prefix="/pipeline_runs")
    client = TestClient(app)

    get_run, cancel_wf, update_status, get_user, dismiss = _cancel_mocks(
        pipeline_run={
            "jurisdiction_ocdid": TEST_OCDID,
            "changeset_id": None,
        }
    )
    with get_run, cancel_wf, update_status as mock_status, get_user, dismiss as mock_dismiss:
        response = client.post(f"/pipeline_runs/{TEST_CHANGESET_ID}/cancel")

    assert response.status_code == 200
    assert mock_status.await_args.kwargs["status"] == "CANCELLED"
    mock_dismiss.assert_not_awaited()


@pytest.mark.unit
def test_cancel_settles_the_review_as_well_as_the_run():
    """Cancelling is a person deciding this scrape will not be published. Without the dismissal
    the request sits at "pending" forever: nothing reviews a run that never finished, so no
    later action would ever resolve it."""
    app = FastAPI()
    app.dependency_overrides[get_optional_user] = lambda: MOCK_IDENTITY
    app.include_router(pipeline_runs_router.get_router(None), prefix="/pipeline_runs")
    client = TestClient(app)

    get_run, cancel_wf, update_status, get_user, dismiss = _cancel_mocks()
    with get_run, cancel_wf as mock_cancel, update_status as mock_status, get_user, dismiss as mock_dismiss:
        response = client.post(f"/pipeline_runs/{TEST_CHANGESET_ID}/cancel")

    assert response.status_code == 200
    mock_cancel.assert_awaited_once_with(TEST_OCDID)
    assert mock_status.await_args.kwargs["status"] == "CANCELLED"
    mock_dismiss.assert_awaited_once_with(
        TEST_MINTED_CHANGESET_ID, DismissalReason.CANCELLED, resolved_by_user_id="user-1"
    )


@pytest.mark.unit
def test_cancel_does_not_dismiss_when_the_workflow_refuses_to_stop():
    """A failed cancel leaves the run alone; recording it as dismissed would claim a decision
    that did not take effect."""
    app = FastAPI()
    app.dependency_overrides[get_optional_user] = lambda: MOCK_IDENTITY
    app.include_router(pipeline_runs_router.get_router(None), prefix="/pipeline_runs")
    client = TestClient(app)

    get_run, _, update_status, get_user, dismiss = _cancel_mocks()
    with (
        get_run,
        patch("routers.api.pipeline_runs.temporal_service.cancel_workflow",
              new_callable=AsyncMock, side_effect=RuntimeError("temporal down")),
        update_status,
        get_user,
        dismiss as mock_dismiss,
    ):
        response = client.post(f"/pipeline_runs/{TEST_CHANGESET_ID}/cancel")

    assert response.status_code == 500
    mock_dismiss.assert_not_awaited()


# ── POST /batch — one durable workflow per state ─────────────────────────────
# It used to select candidates and register a changeset each *before* starting Temporal, which
# left orphans whenever the caller died in between and could not be driven by a Schedule.


@pytest.mark.unit
def test_batch_starts_a_workflow_and_does_not_pick_candidates(client):
    """The workflow finds its own work. If the route still resolved candidates, a scheduled
    scrape — which can only pass a state — would have no way to reach the same path."""
    with patch(
        "routers.api.pipeline_runs.temporal_service.start_collector_state_workflow",
        new_callable=AsyncMock,
        return_value="people-collector-state-wa",
    ) as start, patch(
        "routers.api.pipeline_runs.candidate_service.claim_jurisdictions_for_people_collector",
        new_callable=AsyncMock,
    ) as claim:
        response = client.post("/pipeline_runs/batch", json={"state": "wa"})

    assert response.status_code == 200
    assert response.json()["data"]["workflow_id"] == "people-collector-state-wa"
    claim.assert_not_awaited()
    # No count: "scrape this state" means every jurisdiction due, and the workflow decides how
    # many that is. The concurrency window is the API's to supply — a workflow cannot read it
    # itself without breaking replay.
    start.assert_awaited_once()
    assert start.await_args.args[:3] == (PipelineRunKind.PEOPLE_COLLECTOR, "wa", None)


def _batch_client():
    """Its own client, undecorated: `client` is always an admin, and these tests vary the role."""
    app = FastAPI()
    app.include_router(pipeline_runs_router.get_router(None), prefix="/pipeline_runs")
    return TestClient(app)


@pytest.mark.unit
@pytest.mark.parametrize(
    "role", [UserRole.DEFAULT, UserRole.CONTRIBUTORS, UserRole.MAINTAINERS]
)
def test_batch_is_refused_below_admin(role):
    """Moved off the changesets page along with its own page (Pipelines): triggering a state's
    scrape now costs the same trust as reading what one costs."""
    client = _batch_client()
    _as(client, role)

    response = client.post("/pipeline_runs/batch", json={"state": "wa"})

    assert response.status_code == 403


@pytest.mark.unit
def test_batch_is_allowed_for_an_admin():
    client = _batch_client()
    _as(client, UserRole.ADMINS)
    with patch(
        "routers.api.pipeline_runs.temporal_service.start_collector_state_workflow",
        new_callable=AsyncMock,
        return_value="people-collector-state-wa",
    ):
        response = client.post("/pipeline_runs/batch", json={"state": "wa"})

    assert response.status_code == 200


@pytest.mark.unit
def test_claim_registers_and_returns_the_work(service_client):
    """Synchronous, unlike `/register`: the workflow must know the changesets exist before it
    dispatches anything at them."""
    items = [{"jurisdiction_ocdid": "ocd/x", "changeset_id": "c1", "name": "X", "url": "u"}]
    with patch(
        "routers.api.pipeline_runs.candidate_service.claim_jurisdictions_for_people_collector",
        new_callable=AsyncMock,
        return_value=items,
    ):
        response = service_client.post(
            "/pipeline_runs/batch/claim", json={"state": "wa", "num_jurisdictions": 1}
        )

    assert response.status_code == 200
    assert response.json()["data"]["jurisdictions"] == items


@pytest.mark.unit
def test_claim_404s_for_an_unknown_state(service_client):
    with patch(
        "routers.api.pipeline_runs.candidate_service.claim_jurisdictions_for_people_collector",
        new_callable=AsyncMock,
        side_effect=ValueError("No such state: zz"),
    ):
        response = service_client.post("/pipeline_runs/batch/claim", json={"state": "zz"})

    assert response.status_code == 404


@pytest.mark.unit
def test_budget_cap_reports_none_when_nothing_is_reached(service_client):
    with patch(
        "routers.api.pipeline_runs.spend_budget_service.cap_reached_for",
        new_callable=AsyncMock,
        return_value=None,
    ):
        response = service_client.get("/pipeline_runs/budget_cap", params={"state": "wa"})

    assert response.status_code == 200
    assert response.json()["data"]["cap"] is None


@pytest.mark.unit
def test_budget_cap_names_which_cap_was_reached(service_client):
    with patch(
        "routers.api.pipeline_runs.spend_budget_service.cap_reached_for",
        new_callable=AsyncMock,
        return_value=Cap.STATE_MONTH,
    ):
        response = service_client.get("/pipeline_runs/budget_cap", params={"state": "wa"})

    assert response.status_code == 200
    assert response.json()["data"]["cap"] == Cap.STATE_MONTH.value


def _as(client, role):
    client.app.dependency_overrides[get_optional_user] = lambda: Identity(
        type="session",
        provider="github",
        provider_user_id="u1",
        email="u@x.com",
        role=role,
        user_id="user-1",
    )




@pytest.mark.unit
def test_a_collector_run_is_told_its_kinds_config_and_its_cap(service_client):
    collector_config = AsyncMock(return_value=CollectorConfig(name="Stowe town", laws=[]))
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={
        "jurisdiction_ocdid": TEST_OCDID, "pipeline_run_cap_usd": "0.5000", "kind": PipelineRunKind.GOVERNING_LAW_COLLECTOR,
    }), patch.dict("routers.api.pipeline_runs.COLLECTOR_CONFIGS", {PipelineRunKind.GOVERNING_LAW_COLLECTOR: collector_config}):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/collector_config")

    assert response.status_code == 200, response.text
    assert response.json() == {"name": "Stowe town", "laws": [], "pipeline_run_cap_usd": "0.5000"}
    collector_config.assert_awaited_once_with(TEST_OCDID)


@pytest.mark.unit
def test_a_collector_run_gets_its_laws_with_the_ids_it_stores_under(service_client):
    saved = CollectedLaw(id="row-1", jurisdiction_ocdid=TEST_OCDID, kind=LawKind.CODE, url="https://library.municode.com/vt/stowe", added_by_user_id="user-1", text=None, url_copy=None)
    collector_config = AsyncMock(return_value=CollectorConfig(name="Stowe town", laws=[saved]))
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={
        "jurisdiction_ocdid": TEST_OCDID, "pipeline_run_cap_usd": "0.5000", "kind": PipelineRunKind.GOVERNING_LAW_COLLECTOR,
    }), patch.dict("routers.api.pipeline_runs.COLLECTOR_CONFIGS", {PipelineRunKind.GOVERNING_LAW_COLLECTOR: collector_config}):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/collector_config")

    assert response.json()["laws"] == [saved.model_dump(mode="json")]


@pytest.mark.unit
@pytest.mark.parametrize("collected", [True, False])
def test_a_people_run_is_told_the_posts_its_governing_law_establishes(service_client, collected):
    member = GoverningLawPost(
        role="member", label="Selectboard member", organization_id="Selectboard", maximum_memberships=5,
        sources=[Source(url="https://example.gov/charter", note="five members", extras=SourceExtras(law_version_id="charter", matched_in=QuoteScope.SENTENCE))],
    )
    organizations = GoverningLawOrganizations(
        posts=[member], extras=GoverningLawOrganizationsExtras(newest_law_version_seen_at=datetime(2026, 10, 22, tzinfo=timezone.utc))
    )
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={
        "jurisdiction_ocdid": TEST_OCDID, "arguments_json": {}, "pipeline_run_cap_usd": None,
    }), patch(
        "routers.api.pipeline_runs.government_forms_db.get_resolved_government", new_callable=AsyncMock, return_value=NOTHING_RESOLVED
    ), patch(
        "routers.api.pipeline_runs.published_source_pages", new_callable=AsyncMock, return_value=[]
    ), patch(
        "routers.api.pipeline_runs.extras_organizations_service.get_extras_organizations",
        new_callable=AsyncMock, return_value=organizations if collected else None,
    ):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/config")

    assert response.status_code == 200, response.text
    assert response.json()["governing_law_posts"] == ([member.model_dump(mode="json")] if collected else [])


@pytest.mark.unit
@pytest.mark.parametrize("arguments, reused", [({}, True), ({USE_CACHE_ARGUMENT: True}, True), ({USE_CACHE_ARGUMENT: False}, False)])
def test_a_people_run_started_without_the_cache_is_given_no_published_pages(service_client, arguments, reused):
    page = PublishedSourcePage(
        read_source_page_id="read-1", source_url="https://example.gov/selectboard", page_hash="p", prompt_hash="q",
    )
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={
        "jurisdiction_ocdid": TEST_OCDID, "arguments_json": arguments, "pipeline_run_cap_usd": None,
    }), patch(
        "routers.api.pipeline_runs.government_forms_db.get_resolved_government", new_callable=AsyncMock, return_value=NOTHING_RESOLVED
    ), patch(
        "routers.api.pipeline_runs.published_source_pages", new_callable=AsyncMock, return_value=[page]
    ), patch(
        "routers.api.pipeline_runs.extras_organizations_service.get_extras_organizations", new_callable=AsyncMock, return_value=None,
    ):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/config")

    assert response.status_code == 200, response.text
    assert response.json()["published_source_pages"] == ([page.model_dump()] if reused else [])


@pytest.mark.unit
@pytest.mark.parametrize("stored", [True, False])
def test_an_organizations_run_finds_an_answer_by_its_input_hash(service_client, stored):
    organizations = GoverningLawOrganizations(
        posts=[], extras=GoverningLawOrganizationsExtras(newest_law_version_seen_at=datetime(2026, 10, 22, tzinfo=timezone.utc), input_hash="7c21")
    )
    found = AsyncMock(return_value=organizations if stored else None)
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={"jurisdiction_ocdid": TEST_OCDID}), patch(
        "routers.api.pipeline_runs.extras_organizations_service.get_extras_organizations_by_input_hash", new=found
    ):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/extras_organizations/7c21")

    assert response.status_code == (200 if stored else 404), response.text
    if stored:
        assert response.json() == {"data": organizations.model_dump(mode="json")}
    found.assert_awaited_once_with("7c21")


@pytest.mark.unit
def test_an_unknown_run_finds_no_answer_by_input_hash(service_client):
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value=None):
        assert service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/extras_organizations/7c21").status_code == 404


@pytest.mark.unit
def test_the_collector_config_of_an_unknown_run_or_a_scrape_is_404(service_client):
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value=None):
        assert service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/collector_config").status_code == 404

    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={
        "jurisdiction_ocdid": TEST_OCDID, "pipeline_run_cap_usd": None, "kind": PipelineRunKind.PEOPLE_COLLECTOR,
    }):
        assert service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/collector_config").status_code == 404


@pytest.mark.unit
@pytest.mark.parametrize("kind, unknown_jurisdiction", [
    (PipelineRunKind.GOVERNING_LAW_COLLECTOR, governing_law_service.UnknownJurisdiction),
    (PipelineRunKind.ORGANIZATIONS_COLLECTOR, extras_organizations_service.UnknownJurisdiction),
])
def test_the_collector_config_of_a_jurisdiction_gone_from_the_database_is_404(service_client, kind, unknown_jurisdiction):
    collector_config = AsyncMock(side_effect=unknown_jurisdiction(TEST_OCDID))
    with patch("routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={
        "jurisdiction_ocdid": TEST_OCDID, "pipeline_run_cap_usd": None, "kind": kind,
    }), patch.dict("routers.api.pipeline_runs.COLLECTOR_CONFIGS", {kind: collector_config}):
        response = service_client.get(f"/pipeline_runs/{TEST_CHANGESET_ID}/collector_config")

    assert response.status_code == 404
    collector_config.assert_awaited_once_with(TEST_OCDID)


@pytest.mark.unit
def test_a_collector_runs_upload_goes_to_the_collector_handler_not_the_scrapes(service_client):
    with patch(
        "routers.api.pipeline_runs.get_pipeline_run", new_callable=AsyncMock, return_value={"kind": PipelineRunKind.GOVERNING_LAW_COLLECTOR}
    ), patch("routers.api.pipeline_runs.pipeline_run_submissions.handle_pipeline_run_submission", new_callable=AsyncMock) as collector, patch(
        "routers.api.pipeline_runs.people_collector.handle_submit_pipeline_run_artifacts", new_callable=AsyncMock
    ) as scrape:
        response = service_client.post(
            f"/pipeline_runs/{TEST_CHANGESET_ID}/submit",
            data={"jurisdiction_ocdid": TEST_OCDID, "pipeline_run_status": "SUCCESS"},
            files={"file": ("run.zip", b"PK\x05\x06" + b"\x00" * 18, "application/zip")},
        )

    assert response.status_code == 200, response.text
    assert collector.await_args is not None
    assert collector.await_args.args[:2] == (PipelineRunKind.GOVERNING_LAW_COLLECTOR, TEST_CHANGESET_ID)
    scrape.assert_not_awaited()
