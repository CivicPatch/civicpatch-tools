from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from runners.pipeline01_governing_law_collector import read
from runners.pipeline01_governing_law_collector.fetchers import OffLimits, RefusedByHost
from runners.pipeline01_governing_law_collector.schemas import FetchedPage
from services.polite import DisallowedByRobots
from shared.utils.run_reports import TriedReason

pytestmark = pytest.mark.unit

FETCH = "runners.pipeline01_governing_law_collector.read.fetchers.fetch"
_URL = "https://stowe.gov/charter"
_TEXT = "§ 1. Corporate existence retained. " * 40


def _html(body: str, by_browser: bool = False) -> FetchedPage:
    return FetchedPage(url=_URL, content_type="text/html", body=f"<html><body><article>{body}</article></body></html>".encode(), by_browser=by_browser)


async def _read(fetch: AsyncMock) -> read.ReadPage:
    with patch(FETCH, new=fetch), patch("utils.request_utils.asyncio.sleep", new=AsyncMock()):
        return await read.read(_URL, MagicMock())


@pytest.mark.asyncio
async def test_a_page_read_plain_is_not_fetched_again():
    fetch = AsyncMock(return_value=_html(_TEXT))

    page = await _read(fetch)

    assert "Corporate existence retained" in page.markdown
    assert [call.kwargs["by_browser"] for call in fetch.await_args_list] == [False]


@pytest.mark.asyncio
async def test_a_nearly_empty_page_is_fetched_again_by_browser():
    fetch = AsyncMock(side_effect=[_html(""), _html(_TEXT, by_browser=True)])

    page = await _read(fetch)

    assert page.page.by_browser
    assert [call.kwargs["by_browser"] for call in fetch.await_args_list] == [False, True]


@pytest.mark.asyncio
async def test_a_page_empty_even_by_browser_is_unread():
    with pytest.raises(read.Unread) as unread:
        await _read(AsyncMock(return_value=_html("")))

    assert unread.value.reason == TriedReason.FAILED


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error,reason",
    [
        (RefusedByHost(_URL, 403), TriedReason.REFUSED),
        (RefusedByHost(_URL, 403, challenged=True), TriedReason.CHALLENGED),
        (OffLimits(_URL), TriedReason.OFF_LIMITS),
        (DisallowedByRobots(_URL), TriedReason.DISALLOWED_BY_ROBOTS),
        (httpx.ConnectError("down"), TriedReason.FAILED),
    ],
)
async def test_a_hosts_refusal_is_kept_as_the_reason(error: Exception, reason: TriedReason):
    with pytest.raises(read.Unread) as unread:
        await _read(AsyncMock(side_effect=error))

    assert (unread.value.url, unread.value.reason) == (_URL, reason)


@pytest.mark.asyncio
async def test_an_unsupported_file_is_unread():
    page = FetchedPage(url=_URL, content_type="image/png", body=b"\x89PNG", by_browser=False)

    with pytest.raises(read.Unread) as unread:
        await _read(AsyncMock(return_value=page))

    assert unread.value.reason == TriedReason.FAILED
