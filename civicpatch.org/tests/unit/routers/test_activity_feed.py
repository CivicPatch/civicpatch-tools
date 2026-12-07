from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import activity_feed
from schemas.activity import ActivityLinePage, ActivityWho

pytestmark = pytest.mark.unit


@pytest.fixture
def anonymous_client() -> TestClient:
    app = FastAPI()
    app.include_router(activity_feed.get_router())
    return TestClient(app)


def test_the_feed_is_atom_and_open_to_an_anonymous_visitor(anonymous_client):
    lines = AsyncMock(return_value=ActivityLinePage(total=0, keys=[], entries=[], runs=[]))
    with (
        patch("database.activity_lines.get_activity_lines", lines),
        patch("routers.activity_feed.instance_url", return_value="https://civicpatch.org"),
    ):
        response = anonymous_client.get(activity_feed.ACTIVITY_FEED_PATH)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(activity_feed.FEED_MEDIA_TYPE)
    assert "<id>https://civicpatch.org/activities.xml</id>" in response.text
    assert lines.await_args.args[0] == ActivityWho.EVERYONE
    assert lines.await_args.kwargs["include_runs"] is True
