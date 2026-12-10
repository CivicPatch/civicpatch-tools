from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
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


async def _read(fetch: AsyncMock, slept: AsyncMock | None = None) -> read.ReadPage:
    with patch(FETCH, new=fetch), patch("utils.request_utils.asyncio.sleep", new=slept or AsyncMock()):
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


_NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "refused,wait",
    [
        (RefusedByHost(_URL, 429, retry_after="5"), 5.0),
        (RefusedByHost(_URL, 429, retry_after=format_datetime(_NOW + timedelta(seconds=10), usegmt=True)), 10.0),
        (RefusedByHost(_URL, 429, retry_after=format_datetime(_NOW - timedelta(seconds=10), usegmt=True)), 0.0),
        (RefusedByHost(_URL, 429), None),
        (RefusedByHost(_URL, 429, retry_after="soon"), None),
        (RefusedByHost(_URL, 429, retry_after="\u00b2"), None),
        (RefusedByHost(_URL, 429, retry_after="3600"), None),
        (RefusedByHost(_URL, 403, retry_after="5"), None),
    ],
)
def test_a_429_waits_only_as_long_as_its_host_said_and_never_past_the_longest_pause(refused: RefusedByHost, wait: float | None):
    assert read.retry_wait_seconds(refused, _NOW) == wait


@pytest.mark.asyncio
async def test_a_429_that_says_when_is_asked_again_then():
    fetch = AsyncMock(side_effect=[RefusedByHost(_URL, 429, retry_after="3"), _html(_TEXT)])
    slept = AsyncMock()

    page = await _read(fetch, slept)

    assert "Corporate existence retained" in page.markdown
    assert fetch.await_count == 2
    slept.assert_awaited_once_with(3.0)


@pytest.mark.asyncio
async def test_a_429_that_does_not_say_when_is_refused_at_once():
    fetch = AsyncMock(side_effect=RefusedByHost(_URL, 429))

    with pytest.raises(read.Unread) as unread:
        await _read(fetch)

    assert unread.value.reason == TriedReason.REFUSED
    assert fetch.await_count == 1


@pytest.mark.asyncio
async def test_a_host_that_keeps_refusing_is_refused_after_the_retries():
    fetch = AsyncMock(side_effect=RefusedByHost(_URL, 429, retry_after="1"))

    with pytest.raises(read.Unread) as unread:
        await _read(fetch)

    assert unread.value.reason == TriedReason.REFUSED
    assert fetch.await_count == read.FETCH_RETRIES + 1
