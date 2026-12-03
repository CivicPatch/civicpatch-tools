from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from lib.auth import get_optional_user
from schemas.common import Identity, UserRole

from core.activity_feed import activity_types_for
from routers.api import activity as activities_router
from schemas.activity import (
    ActivityEntry,
    ActivityKind,
    ActivityLineKey,
    ActivityLinePage,
    ActivityLineSource,
    ActivityWho,
)
from shared.utils.statuses import ActivityType

_IDENTITY = Identity(
    type="cookie",
    provider="supabase",
    provider_user_id="user-uuid",
    email="user@example.com",
    role=UserRole.DEFAULT.value,
)

PUBLICATION_ROW = {
    "jurisdiction_ocdid": "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    "jurisdiction_name": "Seattle city",
    "state": "wa",
    "commit_url": "https://github.com/org/open-data/commit/abc123",
    "kind": "scrape",
    "created_at": "2026-05-24T13:27:00+00:00",
    "review_count": 1,
}

T0 = datetime(2026, 12, 2, 17, 0, tzinfo=UTC)

ENTRY = ActivityEntry(
    id="cl-1",
    type=ActivityType.EDIT_PERSON,
    jurisdiction_ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    jurisdiction_path="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    jurisdiction_name="Seattle city",
    changeset_id=None,
    changes=None,
    author_name="michelle@civicpatch.org",
    author_role="admins",
    is_system=False,
    created_at=T0,
    summary="Edited Jane Doe (1 field)",
)


def _page(total: int = 0, entries: list[ActivityEntry] | None = None) -> ActivityLinePage:
    found = entries or []
    return ActivityLinePage(
        total=total,
        keys=[ActivityLineKey(line_id=entry.id, source=ActivityLineSource.ACTIVITY, last_at=T0) for entry in found],
        entries=found,
        runs=[],
    )


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.dependency_overrides[get_optional_user] = lambda: _IDENTITY
    app.include_router(activities_router.get_router(), prefix="/activities")
    return TestClient(app)


@pytest.fixture
def anonymous_client() -> TestClient:
    app = FastAPI()
    app.include_router(activities_router.get_router(), prefix="/activities")
    return TestClient(app)


LINES = "database.activity_lines.get_activity_lines"


@pytest.mark.unit
def test_people_and_every_kind_is_the_default(client):
    with patch(LINES, new_callable=AsyncMock, return_value=_page()) as mock_get:
        response = client.get("/activities")

    assert response.status_code == 200
    mock_get.assert_awaited_once_with(
        ActivityWho.PEOPLE,
        activity_types_for(list(ActivityKind)),
        include_runs=True,
        limit=20,
        offset=0,
    )


@pytest.mark.unit
def test_quarantined_is_passed_through(client):
    # Every signed-in user may see quarantined changes: the router mount already requires
    # that, so there is no further role check here.
    with patch(LINES, new_callable=AsyncMock, return_value=_page()) as mock_get:
        client.get("/activities", params={"who": "quarantined"})

    assert mock_get.await_args.args[0] == ActivityWho.QUARANTINED


@pytest.mark.unit
def test_kinds_without_scrapes_leave_runs_out(client):
    with patch(LINES, new_callable=AsyncMock, return_value=_page()) as mock_get:
        client.get("/activities", params=[("kinds", "edits"), ("kinds", "posts")])

    args = mock_get.await_args
    assert args.args[1] == activity_types_for([ActivityKind.EDITS, ActivityKind.POSTS])
    assert args.kwargs["include_runs"] is False


@pytest.mark.unit
def test_pagination_offset_computed_from_page(client):
    with patch(LINES, new_callable=AsyncMock, return_value=_page(total=45)) as mock_get:
        response = client.get("/activities", params={"page": 3, "per_page": 10})

    assert (mock_get.await_args.kwargs["limit"], mock_get.await_args.kwargs["offset"]) == (10, 20)
    body = response.json()
    assert (body["total_items"], body["page"], body["total_pages"]) == (45, 3, 5)


@pytest.mark.unit
@pytest.mark.parametrize("params", [{"who": "everybody"}, {"kinds": "everything"}])
def test_unknown_filters_are_rejected(client, params):
    assert client.get("/activities", params=params).status_code == 422


@pytest.mark.unit
def test_a_page_comes_back_as_lines(client):
    with patch(LINES, new_callable=AsyncMock, return_value=_page(total=1, entries=[ENTRY])):
        response = client.get("/activities")

    [line] = response.json()["data"]
    assert (line["id"], line["kind"], line["summary"]) == ("cl-1", "edits", "Edited Jane Doe (1 field)")
    assert line["jurisdiction_path"] == ENTRY.jurisdiction_ocdid


@pytest.mark.unit
def test_activity_endpoint_rejects_anonymous_visitor(anonymous_client):
    response = anonymous_client.get("/activities")
    assert response.status_code == 403


# ── GET /activities/recent-publications (public) ──────────────────────


@pytest.mark.unit
def test_recent_publications_is_open_to_an_anonymous_visitor(anonymous_client):
    with patch(
        "database.activity.get_recent_publications",
        new_callable=AsyncMock,
        return_value=[PUBLICATION_ROW],
    ):
        response = anonymous_client.get("/activities/recent-publications")

    assert response.status_code == 200
    entry = response.json()["data"][0]
    assert entry["jurisdiction_name"] == "Seattle city"
    assert entry["commit_url"] == "https://github.com/org/open-data/commit/abc123"


@pytest.mark.unit
def test_recent_publications_carries_no_review_detail(anonymous_client):
    """The public feed must never leak the raw diff or the internal summary text — only
    the fields `PublicPublication` declares reach the response."""
    with patch(
        "database.activity.get_recent_publications",
        new_callable=AsyncMock,
        return_value=[PUBLICATION_ROW],
    ):
        response = anonymous_client.get("/activities/recent-publications")

    entry = response.json()["data"][0]
    assert "changes" not in entry
    assert "summary" not in entry


@pytest.mark.unit
def test_recent_publications_carries_no_author_info(anonymous_client):
    """The public feed says which jurisdiction changed, not who changed it — even if the
    DB layer's row happened to carry author fields, PublicPublication doesn't declare them,
    so they must never reach the response."""
    row = {**PUBLICATION_ROW, "author_name": "michelle@civicpatch.org", "author_role": "admins"}
    with patch(
        "database.activity.get_recent_publications",
        new_callable=AsyncMock,
        return_value=[row],
    ):
        response = anonymous_client.get("/activities/recent-publications")

    entry = response.json()["data"][0]
    assert "author_name" not in entry
    assert "author_role" not in entry


@pytest.mark.unit
def test_recent_publications_uses_the_requested_limit(anonymous_client):
    with patch(
        "database.activity.get_recent_publications", new_callable=AsyncMock, return_value=[]
    ) as mock_get:
        anonymous_client.get("/activities/recent-publications", params={"limit": 5})

    mock_get.assert_awaited_once_with(5)


@pytest.mark.unit
def test_recent_publications_defaults_to_a_small_limit(anonymous_client):
    with patch(
        "database.activity.get_recent_publications", new_callable=AsyncMock, return_value=[]
    ) as mock_get:
        anonymous_client.get("/activities/recent-publications")

    mock_get.assert_awaited_once_with(10)


@pytest.mark.unit
def test_recent_publications_carries_a_review_count(anonymous_client):
    """Grouping happens in the DB query — the router just has to carry the count through
    rather than dropping it, so a heavily-reviewed town says so instead of looking like
    one town filled several of the feed's slots."""
    row = {**PUBLICATION_ROW, "review_count": 3}
    with patch(
        "database.activity.get_recent_publications",
        new_callable=AsyncMock,
        return_value=[row],
    ):
        response = anonymous_client.get("/activities/recent-publications")

    assert response.json()["data"][0]["review_count"] == 3


# ── GET /activities/counts ───────────────────────────────────────────────

COUNT = "database.activity_lines.count_activity_lines"


@pytest.mark.unit
def test_counts_cover_every_who_and_every_kind(client):
    with patch(COUNT, new_callable=AsyncMock, return_value=3):
        response = client.get("/activities/counts")

    data = response.json()["data"]
    assert set(data["who"]) == {who.value for who in ActivityWho}
    assert set(data["kinds"]) == {kind.value for kind in ActivityKind}


@pytest.mark.unit
def test_a_kind_is_counted_under_the_who_picked(client):
    with patch(COUNT, new_callable=AsyncMock, return_value=0) as mock_count:
        client.get("/activities/counts", params={"who": "system"})

    scrapes = [call for call in mock_count.await_args_list if call.kwargs["include_runs"] and len(call.args[1]) == 0]
    assert [call.args[0] for call in scrapes] == [ActivityWho.SYSTEM]


@pytest.mark.unit
def test_counts_reject_anonymous_visitors(anonymous_client):
    assert anonymous_client.get("/activities/counts").status_code == 403
