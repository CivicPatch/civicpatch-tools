import pytest
from runners.pipeline01_governing_law_collector.fetch_check import FetchStatus, FetchWay, page_check, refusal_check
from runners.pipeline01_governing_law_collector.fetchers import RefusedByHost
from converters.page import FetchedPage

pytestmark = pytest.mark.unit

_URL = "https://library.municode.com/ca/oakland/codes/code_of_ordinances"
_TEXT = "§ 1. Corporate existence retained. " * 40


def _page(body: str, content_type: str = "text/html") -> FetchedPage:
    return FetchedPage(url=_URL, content_type=content_type, body=f"<html><body><article>{body}</article></body></html>".encode(), by_browser=False)


def test_a_page_with_text_is_ok():
    assert page_check(_URL, FetchWay.PLAIN, _page(_TEXT)).status == FetchStatus.OK


def test_a_shell_page_is_nearly_empty():
    assert page_check(_URL, FetchWay.PLAIN, _page("Loading...")).status == FetchStatus.NEARLY_EMPTY


def test_a_page_no_converter_reads_failed():
    image = FetchedPage(url=_URL, content_type="image/png", body=b"\x89PNG\r\n\x1a\n an image", by_browser=False)

    assert page_check(_URL, FetchWay.BROWSER, image).status == FetchStatus.FAILED


def test_a_challenge_is_told_apart_from_a_plain_refusal():
    challenged = refusal_check(_URL, FetchWay.PLAIN, RefusedByHost(_URL, 403, challenged=True))
    refused = refusal_check(_URL, FetchWay.PLAIN, RefusedByHost(_URL, 403))

    assert (challenged.status, refused.status) == (FetchStatus.CHALLENGED, FetchStatus.REFUSED)
