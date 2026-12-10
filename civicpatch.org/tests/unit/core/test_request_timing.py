import pytest

from core.request_timing import request_log_line, server_timing_header

pytestmark = pytest.mark.unit


def test_a_request_is_one_logfmt_line_named_by_its_route_template():
    line = request_log_line("GET", "/api/v1/jurisdictions/{jurisdiction_ocdid}", 200, 1312)

    assert line == "request method=GET route=/api/v1/jurisdictions/{jurisdiction_ocdid} status=200 duration_ms=1312"


def test_the_server_timing_header_gives_the_duration_in_milliseconds():
    assert server_timing_header(42) == "app;dur=42"
