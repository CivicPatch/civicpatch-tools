from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from fastapi.templating import Jinja2Templates

from frontend.vite import vite_asset, vite_css
from routers.frontend import build_permissions, get_router, needs_username, register_page_redirects
from schemas.common import Identity, UserRole
from lib.auth import get_optional_user
from schemas.jurisdictions import GovernmentFormSummary, JurisdictionDetailsFields
from schemas.laws import LawRead, LawsPane
from shared.schemas import GoverningLawOrganizations, GoverningLawOrganizationsExtras, GovernmentForm, LawKind, SavedLaw
from shared.utils.run_reports import TriedReason


_LADDER_ORDER = [UserRole.DEFAULT, UserRole.CONTRIBUTORS, UserRole.MAINTAINERS, UserRole.ADMINS]


def _identity(*roles: UserRole) -> Identity:
    """Build an Identity at the highest level in `roles`.

    The vararg signature preserves call-site compatibility from the pre-ladder
    days — callers used to pass `(UserRole.CONTRIBUTORS, UserRole.DEFAULT)` for a flat
    set; now the highest of those collapses to a single role.
    """
    if roles:
        highest = max(roles, key=_LADDER_ORDER.index)
        role_value = highest.value
    else:
        role_value = UserRole.DEFAULT.value
    return Identity(
        type="session",
        provider="github",
        provider_user_id="123",
        email="user@example.com",
        role=role_value,
    )


DEFAULT = _identity(UserRole.DEFAULT)
CONTRIBUTOR = _identity(UserRole.CONTRIBUTORS, UserRole.DEFAULT)
MAINTAINER = _identity(UserRole.MAINTAINERS, UserRole.DEFAULT)
ADMIN = _identity(UserRole.ADMINS, UserRole.DEFAULT)


# ── build_permissions ─────────────────────────────────────────────────────────

@pytest.mark.unit
def test_permissions_unauthenticated():
    p = build_permissions(None)
    assert p["can_view_queue_page"] is False
    assert p["can_scrape"] is False
    assert p["can_view_reviews_page"] is False
    assert p["can_view_issues_page"] is False
    assert p["can_reject_scrape"] is False


@pytest.mark.unit
def test_permissions_default_role():
    p = build_permissions(DEFAULT)
    assert p["can_view_queue_page"] is False  # Contributors+ only
    assert p["can_scrape"] is False
    assert p["can_view_reviews_page"] is True
    assert p["can_view_issues_page"] is False
    assert p["can_reject_scrape"] is False  # contributor+ only


@pytest.mark.unit
def test_permissions_contributor_role():
    p = build_permissions(CONTRIBUTOR)
    assert p["can_view_queue_page"] is True  # introduced at Contributor
    assert p["can_scrape"] is False
    assert p["can_view_reviews_page"] is True
    assert p["can_view_issues_page"] is False
    assert p["can_reject_scrape"] is True  # introduced at Contributor


@pytest.mark.unit
def test_permissions_maintainer_role():
    """Maintainer inherits Contributor's powers under the ladder.
    Issues page is now Admin-only — Maintainer does not see it."""
    p = build_permissions(MAINTAINER)
    assert p["can_view_queue_page"] is True
    # One permission: whether you may scrape. Which mode it dispatches is the environment's
    # decision, made server side, not a capability a role carries.
    assert p["can_scrape"] is True
    assert p["can_batch_scrape"] is False  # Admin-only
    assert p["can_view_reviews_page"] is True
    assert p["can_view_issues_page"] is False  # Admin-only
    assert p["can_view_gallery_page"] is False  # Admin-only
    assert p["can_reject_scrape"] is True


@pytest.mark.unit
def test_permissions_admin_role():
    """Admin inherits Maintainer + Contributor powers under the ladder, and
    gains the Issues page on top."""
    p = build_permissions(ADMIN)
    assert p["can_view_queue_page"] is True
    # One permission: whether you may scrape. Which mode it dispatches is the environment's
    # decision, made server side, not a capability a role carries.
    assert p["can_scrape"] is True
    assert p["can_batch_scrape"] is True
    assert p["can_view_issues_page"] is True
    assert p["can_view_gallery_page"] is True
    assert p["can_reject_scrape"] is True
    assert p["can_manage_roles"] is True


@pytest.mark.unit
def test_scrape_permission_does_not_vary_by_environment():
    """These two used to assert that scrape permission changed with the environment. It is a
    role question now — the environment picks the dispatch mode server-side instead, so who may
    scrape must be identical in both."""
    import routers.frontend as frontend_module
    original = frontend_module._is_production
    try:
        for is_production in (True, False):
            frontend_module._is_production = is_production
            assert build_permissions(MAINTAINER)["can_scrape"] is True
            assert build_permissions(ADMIN)["can_scrape"] is True
            assert build_permissions(CONTRIBUTOR)["can_scrape"] is False
            assert build_permissions(DEFAULT)["can_scrape"] is False
            assert build_permissions(None)["can_scrape"] is False
    finally:
        frontend_module._is_production = original


# ── GET /api/permissions ──────────────────────────────────────────────────────

@pytest.fixture
def permissions_client():
    app = FastAPI()
    templates = Jinja2Templates(directory="src/frontend/templates")
    # Page templates call vite_asset/vite_css directly (not through base.html) —
    # main.py registers these as Jinja globals; mirror that here, dev-mode (False),
    # so tests don't need a real build/manifest.json to render a page template.
    templates.env.globals["vite_asset"] = lambda path: vite_asset(path, False)
    templates.env.globals["vite_css"] = lambda path: vite_css(path, False)
    app.include_router(get_router(templates))
    register_page_redirects(app)
    # layouts/base.html resolves CSS/JS via url_for('frontend', path=...) — mount matches
    # main.py's real one so any test rendering a full page template (extends base.html)
    # doesn't 500/NoMatchFound on assets it never actually requests in a unit test.
    app.mount("/frontend", StaticFiles(directory="src/frontend"), name="frontend")
    return app


@pytest.mark.unit
def test_permissions_endpoint_unauthenticated(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    response = client.get("/api/permissions")
    assert response.status_code == 200
    data = response.json()
    assert data["authenticated"] is False
    assert data["data"]["permissions"]["can_view_queue_page"] is False
    assert data["data"]["permissions"]["can_scrape"] is False


@pytest.mark.unit
def test_permissions_endpoint_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: MAINTAINER
    client = TestClient(permissions_client)
    response = client.get("/api/permissions")
    assert response.status_code == 200
    data = response.json()
    assert data["authenticated"] is True
    assert data["data"]["permissions"]["can_view_queue_page"] is True
    assert data["data"]["permissions"]["can_scrape"] is True
    assert data["data"]["permissions"]["can_view_issues_page"] is False  # Admin-only


@pytest.mark.unit
def test_permissions_endpoint_admin(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: ADMIN
    client = TestClient(permissions_client)
    response = client.get("/api/permissions")
    assert response.status_code == 200
    data = response.json()
    assert data["authenticated"] is True
    # Under the ladder, admin >= maintainer, so scrape_remote is now True.
    assert data["data"]["permissions"]["can_scrape"] is True


# ── GET /{state} ──────────────────────

@pytest.mark.unit
def test_state_page_renders(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value={"data": {}}) as lookup:
        response = client.get("/nc")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    lookup.assert_awaited_once_with("ocd-jurisdiction/country:us/state:nc/government")


@pytest.mark.unit
def test_a_single_segment_that_is_no_state_is_not_found(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value=None):
        response = client.get("/favicon.ico")
    assert response.status_code == 404


# The state page lists every level, so the old per-level list paths are gone.
@pytest.mark.unit
def test_the_old_local_list_path_is_gone(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    response = client.get("/nc/local")
    assert response.status_code == 404


# The counties are headings on the localities page, so their own list page is gone.
@pytest.mark.unit
def test_counties_page_is_gone(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    response = client.get("/nc/counties")
    assert response.status_code == 404


# A place's page is its ocdid; the old folder form no longer resolves.
@pytest.mark.unit
def test_a_folder_path_is_not_a_jurisdiction_page(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value={"data": {}}) as lookup:
        response = client.get("/mi/local/county_macomb__place_macomb")
    assert response.status_code == 404
    lookup.assert_not_awaited()


@pytest.mark.unit
def test_the_jurisdiction_page_carries_its_government_form(permissions_client):
    """The page renders from this route, not the jurisdiction GET, so it needs the same fields:
    without them it showed no government form, picker or waiting pull request."""
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    details = JurisdictionDetailsFields(
        government_form=GovernmentFormSummary(
            value=GovernmentForm.TOWNSHIP_BOARD, name="Township board", description="one elected board"
        ),
        government_form_options=[],
        government_form_quote=None,
        open_pull_request_url="https://example.test/pull/7",
        extras_government_form=GovernmentForm.TOWNSHIP_BOARD,
        extras_organizations=None,
        laws=[],
    )
    with (
        patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value={"data": {"name": "Macomb"}}),
        patch("routers.frontend.jurisdiction_details_fields", new_callable=AsyncMock, return_value=details),
    ):
        response = client.get("/ocd-jurisdiction/country:us/state:mi/county:macomb/place:macomb/government")

    assert response.status_code == 200
    assert "township_board" in response.text
    assert "https://example.test/pull/7" in response.text


@pytest.mark.unit
def test_the_jurisdiction_page_renders_when_its_law_has_been_read(permissions_client):
    """What pipeline 2 read carries datetimes; embedding them used to 500 every Vermont page."""
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    details = JurisdictionDetailsFields(
        government_form=None,
        government_form_options=[],
        government_form_quote=None,
        open_pull_request_url=None,
        extras_government_form=None,
        extras_organizations=GoverningLawOrganizations(
            posts=[],
            extras=GoverningLawOrganizationsExtras(newest_law_version_seen_at=datetime(2026, 10, 21, 18, 39, tzinfo=timezone.utc)),
        ),
        laws=[],
    )
    with (
        patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value={"data": {"name": "Stowe"}}),
        patch("routers.frontend.jurisdiction_details_fields", new_callable=AsyncMock, return_value=details),
    ):
        response = client.get("/ocd-jurisdiction/country:us/state:vt/place:stowe/government")

    assert response.status_code == 200
    assert "2026-10-21T18:39:00Z" in response.text


_NO_DETAILS = JurisdictionDetailsFields(
    government_form=None,
    government_form_options=[],
    government_form_quote=None,
    open_pull_request_url=None,
    extras_government_form=None,
    extras_organizations=None,
    laws=[],
)
_STATUTES = SavedLaw(
    id="statutes-1",
    jurisdiction_ocdid="ocd-jurisdiction/country:us/state:vt/government",
    kind=LawKind.STATUTE,
    url="https://legislature.vermont.gov/statutes",
)
_REFUSED = LawRead(law_id="statutes-1", last_read_at=None, parts=0, failure=TriedReason.REFUSED, failing_runs=2)


def _jurisdiction_page(client: TestClient, laws_pane: AsyncMock):
    with (
        patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value={"data": {"name": "Stowe"}}),
        patch("routers.frontend.jurisdiction_details_fields", new_callable=AsyncMock, return_value=_NO_DETAILS),
        patch("routers.frontend.get_laws_pane", laws_pane),
    ):
        return client.get("/ocd-jurisdiction/country:us/state:vt/place:stowe/government")


@pytest.mark.unit
def test_a_signed_in_user_gets_the_laws_panes_state_laws_and_reads(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: MAINTAINER
    laws_pane = AsyncMock(return_value=LawsPane(state_laws=[_STATUTES], law_reads=[_REFUSED]))

    response = _jurisdiction_page(TestClient(permissions_client), laws_pane)

    assert response.status_code == 200
    assert "https://legislature.vermont.gov/statutes" in response.text
    assert "refused" in response.text
    laws_pane.assert_awaited_once_with("ocd-jurisdiction/country:us/state:vt/place:stowe/government")


@pytest.mark.unit
def test_a_visitor_gets_no_pipeline_failures_on_the_page(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    laws_pane = AsyncMock(return_value=LawsPane(state_laws=[_STATUTES], law_reads=[_REFUSED]))

    response = _jurisdiction_page(TestClient(permissions_client), laws_pane)

    assert response.status_code == 200
    assert "law_reads" not in response.text
    laws_pane.assert_not_awaited()


# ── GET /{path}/activity ──────────────────────────────────────────────────────
# Must be registered ahead of the /{path:path} catch-all, which would otherwise take the
# activity path as a jurisdiction path.

@pytest.mark.unit
def test_activity_page_takes_priority_over_catch_all(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch(
        "routers.frontend.get_jurisdiction",
        new_callable=AsyncMock,
        return_value={"data": {"name": "Carbonado"}},
    ):
        response = client.get("/ocd-jurisdiction/country:us/state:wa/place:carbonado/government/activity")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    # The proof it did not fall through: the catch-all renders civ-jurisdiction-page.
    assert "civ-jurisdiction-activity" in response.text


@pytest.mark.unit
def test_activity_page_404s_for_a_jurisdiction_that_does_not_exist(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value=None):
        response = client.get("/ocd-jurisdiction/country:us/state:wa/place:nowhere/government/activity")
    assert response.status_code == 404


_ISSUES_PATH = "/ocd-jurisdiction/country:us/state:wa/place:carbonado/government/issues"


@pytest.mark.unit
@pytest.mark.parametrize("identity", [MAINTAINER, ADMIN])
def test_a_maintainer_opens_a_jurisdictions_issues_page(permissions_client, identity):
    permissions_client.dependency_overrides[get_optional_user] = lambda: identity
    client = TestClient(permissions_client)
    with patch(
        "routers.frontend.get_jurisdiction",
        new_callable=AsyncMock,
        return_value={"data": {"name": "Carbonado"}},
    ):
        response = client.get(_ISSUES_PATH)
    assert response.status_code == 200
    assert "civ-jurisdiction-issues" in response.text
    assert 'jurisdiction_name="Carbonado"' in response.text


@pytest.mark.unit
@pytest.mark.parametrize("identity", [None, DEFAULT, CONTRIBUTOR])
def test_the_issues_page_sends_everyone_below_maintainer_home(permissions_client, identity):
    permissions_client.dependency_overrides[get_optional_user] = lambda: identity
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value={"data": {}}):
        response = client.get(_ISSUES_PATH, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"


@pytest.mark.unit
def test_the_issues_page_404s_for_a_jurisdiction_that_does_not_exist(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: MAINTAINER
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_jurisdiction", new_callable=AsyncMock, return_value=None):
        response = client.get(_ISSUES_PATH)
    assert response.status_code == 404


# ── /activity is a section, not a page ────────────────────────────────────────
# The change log and the cross-state changeset summary are two views of "what has been
# happening". The bare path was the change log's own URL until the split, so it redirects.


def _maintainer() -> Identity:
    return Identity(
        type="session",
        provider="github",
        provider_user_id="m1",
        email="m@x.com",
        role=UserRole.MAINTAINERS,
        user_id="user-m1",
    )


@pytest.mark.unit
def test_the_activities_page_renders_for_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    response = TestClient(permissions_client).get("/activities")

    assert response.status_code == 200


@pytest.mark.unit
def test_the_activities_page_links_its_feed(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    response = TestClient(permissions_client).get("/activities")

    assert '<link rel="alternate" type="application/atom+xml" title="CivicPatch activity" href="/activities.xml">' in response.text


@pytest.mark.unit
def test_the_changesets_page_renders_for_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    client = TestClient(permissions_client)
    response = client.get("/calendar")

    assert response.status_code == 200
    assert "civ-changeset-summaries" in response.text


@pytest.mark.unit
def test_the_changesets_page_is_open_to_any_signed_in_user(permissions_client):
    """Same gate as the change log beside it — the section is one thing."""
    permissions_client.dependency_overrides[get_optional_user] = lambda: Identity(
        type="session",
        provider="github",
        provider_user_id="d1",
        email="d@x.com",
        role=UserRole.DEFAULT,
        user_id="user-d1",
    )
    client = TestClient(permissions_client)
    response = client.get("/calendar")

    assert response.status_code == 200


@pytest.mark.unit
def test_the_changesets_page_is_closed_to_signed_out_visitors(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/calendar")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


# ── GET /roster-comparisons/{id} ───────────────────────────────────────────────
# Maintainers and above, as the API routes behind it.

_RUN_ID = "11111111-1111-1111-1111-111111111111"


@pytest.mark.unit
def test_a_scrapes_pages_are_a_maintainer_permission():
    assert build_permissions(CONTRIBUTOR)["can_view_scrape_pages"] is False
    assert build_permissions(MAINTAINER)["can_view_scrape_pages"] is True


@pytest.mark.unit
def test_roster_comparisons_are_a_maintainer_permission():
    assert build_permissions(CONTRIBUTOR)["can_view_roster_comparisons"] is False
    assert build_permissions(MAINTAINER)["can_view_roster_comparisons"] is True


@pytest.mark.unit
def test_the_roster_comparison_page_renders_its_run_for_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    response = TestClient(permissions_client).get(f"/roster-comparisons/{_RUN_ID}")

    assert response.status_code == 200
    assert f'<roster-comparison-page run_id="{_RUN_ID}">' in response.text


@pytest.mark.unit
def test_the_roster_comparison_page_is_closed_to_a_contributor(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: CONTRIBUTOR
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get(f"/roster-comparisons/{_RUN_ID}")

    assert response.status_code == 303


@pytest.mark.unit
def test_the_roster_comparisons_list_renders_for_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    response = TestClient(permissions_client).get("/roster-comparisons")

    assert response.status_code == 200
    assert "<roster-comparisons-page>" in response.text


@pytest.mark.unit
def test_the_roster_comparisons_list_is_closed_to_a_contributor(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: CONTRIBUTOR
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/roster-comparisons")

    assert response.status_code == 303


@pytest.mark.unit
def test_a_roster_comparison_id_that_is_not_a_uuid_is_refused(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    response = TestClient(permissions_client).get("/roster-comparisons/not-a-run")

    assert response.status_code == 422


# ── GET /pipelines ─────────────────────────────────────────────────────────────
# Cadence, budget and the batch-scrape trigger — also split off the changesets page, and
# also admin-only (`can_batch_scrape`), same reasoning as spend.

@pytest.mark.unit
def test_the_pipelines_page_renders_for_an_admin(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: ADMIN
    client = TestClient(permissions_client)
    response = client.get("/pipelines")

    assert response.status_code == 200
    assert "pipelines-page" in response.text


@pytest.mark.unit
def test_the_pipelines_page_is_closed_to_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/pipelines")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


@pytest.mark.unit
def test_the_pipelines_page_is_closed_to_signed_out_visitors(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/pipelines")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


# ── GET /~{username} ─────────────────────────────────────────────────────────
# A moderation view of someone else's account (rollback, currently) — gated the same as
# `/admin/users` (`can_manage_roles`), not self-service.

_TARGET_USER_ID = "10000000-0000-0000-0000-000000000001"
_TARGET_USERNAME = "target-user"


@pytest.mark.unit
def test_the_user_profile_page_renders_for_an_admin(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: ADMIN
    client = TestClient(permissions_client)
    with patch(
        "routers.frontend.get_user_by_username",
        new_callable=AsyncMock,
        return_value={"id": _TARGET_USER_ID, "username": _TARGET_USERNAME},
    ):
        response = client.get(f"/~{_TARGET_USERNAME}")

    assert response.status_code == 200
    assert "user-profile-page" in response.text
    assert _TARGET_USER_ID in response.text


@pytest.mark.unit
def test_the_user_profile_page_is_closed_to_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get(f"/~{_TARGET_USERNAME}")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


@pytest.mark.unit
def test_the_user_profile_page_is_closed_to_signed_out_visitors(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get(f"/~{_TARGET_USERNAME}")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


# ── GET /gallery ───────────────────────────────────────────────────────────────
# A component catalog for design review, not a data page — gated the same as the rest of
# the Admin menu (`can_view_gallery_page`).

@pytest.mark.unit
def test_the_gallery_page_renders_for_an_admin(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: ADMIN
    client = TestClient(permissions_client)
    response = client.get("/gallery")

    assert response.status_code == 200
    assert "gallery-page" in response.text


@pytest.mark.unit
def test_the_gallery_page_is_closed_to_a_maintainer(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _maintainer
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/gallery")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


@pytest.mark.unit
def test_the_gallery_page_is_closed_to_signed_out_visitors(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/gallery")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


# ── needs_username ────────────────────────────────────────────────────────────
# A fresh account's username is its own id (`database.users.create_user`) — that
# equality is the only signal that sign-up hasn't finished yet.

@pytest.mark.unit
def test_needs_username_is_false_when_signed_out():
    assert needs_username({"authenticated": False, "user_id": None, "username": None}) is False


@pytest.mark.unit
def test_needs_username_is_false_without_a_real_username_mismatch():
    assert (
        needs_username({"authenticated": True, "user_id": "u1", "username": "orchard-fox"})
        is False
    )


@pytest.mark.unit
def test_needs_username_is_false_when_user_id_is_missing():
    # Matches every other fixture in this file: an Identity built without user_id/username
    # (both default None) must not be mistaken for a placeholder-username account.
    assert needs_username({"authenticated": True, "user_id": None, "username": None}) is False


@pytest.mark.unit
def test_needs_username_is_true_when_username_equals_user_id():
    assert needs_username({"authenticated": True, "user_id": "u1", "username": "u1"}) is True


# ── GET /login/username ────────────────────────────────────────────────────────

def _pending_user():
    return Identity(
        type="session",
        provider="supabase",
        provider_user_id="p1",
        email="new@x.com",
        role=UserRole.DEFAULT,
        user_id="pending-id",
        username="pending-id",
    )


@pytest.mark.unit
def test_login_username_page_renders_for_an_account_awaiting_a_username(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _pending_user
    client = TestClient(permissions_client)
    response = client.get("/login/username")

    assert response.status_code == 200
    assert "username-page" in response.text


@pytest.mark.unit
def test_login_username_page_redirects_home_once_a_real_username_is_set(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: Identity(
        type="session",
        provider="supabase",
        provider_user_id="p1",
        email="onboarded@x.com",
        role=UserRole.DEFAULT,
        user_id="user-id",
        username="orchard-fox",
    )
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/login/username")

    assert response.status_code == 303
    assert response.headers["location"] == "/"


@pytest.mark.unit
def test_login_username_page_redirects_signed_out_visitors_to_login(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/login/username")

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


@pytest.mark.unit
def test_index_redirects_an_account_awaiting_a_username(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = _pending_user
    client = TestClient(permissions_client, follow_redirects=False)
    response = client.get("/")

    assert response.status_code == 303
    assert response.headers["location"] == "/login/username"


# ── /connect: signed-in users only ──────────────────────────────────────────


@pytest.mark.unit
def test_connect_page_sends_the_signed_out_home(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    response = TestClient(permissions_client, follow_redirects=False).get("/connect")

    assert (response.status_code, response.headers["location"]) == (303, "/")


# ── Old page urls point at their new homes ──────────────────────────────────


@pytest.mark.unit
@pytest.mark.parametrize(
    ("path", "location"),
    [
        ("/settings", "/overview"),
        ("/settings/api-keys", "/connect"),
        ("/review", "/overview"),
        ("/review?state=nj", "/overview?state=nj"),
        ("/issues", "/issues/pipeline"),
        ("/issues?state=nj", "/issues/pipeline?state=nj"),
        ("/activity", "/activities"),
        ("/activity/all-activity", "/activities"),
        ("/activity/calendar?month=2026-11", "/calendar?month=2026-11"),
        ("/activities/calendar?month=2026-11", "/calendar?month=2026-11"),
    ],
)
def test_old_page_urls_redirect(permissions_client, path, location):
    response = TestClient(permissions_client, follow_redirects=False).get(path)

    assert (response.status_code, response.headers["location"]) == (301, location)


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/issues/pipeline", "/issues/reported"])
def test_both_issues_pages_render_for_an_admin(permissions_client, path):
    permissions_client.dependency_overrides[get_optional_user] = lambda: ADMIN
    response = TestClient(permissions_client).get(path)

    assert response.status_code == 200
    assert "<issues-page>" in response.text


# ── GET /people/{person_id} ──────────────────────

_PERSON_ID = "f272b981-1d92-49c8-81b8-0905c2db126f"


@pytest.mark.unit
def test_a_persons_page_renders_for_someone_we_hold(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_people_by_ids", new_callable=AsyncMock, return_value={_PERSON_ID: object()}):
        response = client.get(f"/people/{_PERSON_ID}")
    assert response.status_code == 200
    assert f'person_id="{_PERSON_ID}"' in response.text


@pytest.mark.unit
def test_a_persons_page_is_not_found_for_someone_we_do_not_hold(permissions_client):
    permissions_client.dependency_overrides[get_optional_user] = lambda: None
    client = TestClient(permissions_client)
    with patch("routers.frontend.get_people_by_ids", new_callable=AsyncMock, return_value={}):
        response = client.get(f"/people/{_PERSON_ID}")
    assert response.status_code == 404
