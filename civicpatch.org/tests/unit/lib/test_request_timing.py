import logging
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.request_timing import RequestTiming

pytestmark = pytest.mark.unit

_LOGGER = "lib.request_timing"


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/things/{thing_id}")
    async def get_thing(thing_id: str) -> dict[str, str]:
        return {"thing_id": thing_id}

    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError("boom")

    app.add_middleware(RequestTiming)
    return app


def _logged_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == _LOGGER]


def test_a_request_logs_its_route_template_not_its_url_and_gets_a_server_timing_header(caplog):
    caplog.set_level(logging.INFO, logger=_LOGGER)

    response = TestClient(_app()).get("/things/abc-123")

    assert re.fullmatch(r"app;dur=\d+", response.headers["server-timing"])
    [line] = _logged_lines(caplog)
    assert re.fullmatch(r"request method=GET route=/things/\{thing_id\} status=200 duration_ms=\d+", line)


def test_a_path_no_route_matches_logs_as_no_route(caplog):
    caplog.set_level(logging.INFO, logger=_LOGGER)

    TestClient(_app()).get("/nowhere")

    [line] = _logged_lines(caplog)
    assert re.fullmatch(r"request method=GET route=no_route status=404 duration_ms=\d+", line)


def test_an_unhandled_error_still_logs_as_a_500(caplog):
    caplog.set_level(logging.INFO, logger=_LOGGER)

    response = TestClient(_app(), raise_server_exceptions=False).get("/broken")

    assert response.status_code == 500
    [line] = _logged_lines(caplog)
    assert re.fullmatch(r"request method=GET route=/broken status=500 duration_ms=\d+", line)
