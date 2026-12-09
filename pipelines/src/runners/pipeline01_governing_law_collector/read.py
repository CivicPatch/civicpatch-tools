"""Reading a url as pipeline 1 does: a plain GET, the browser once when the page came back nearly empty, and a
host's refusal kept as the reason nothing was read."""

import asyncio
from typing import Optional

import httpx
from services.polite import DisallowedByRobots
from shared.utils.run_reports import TriedReason
from utils.log_utils import PipelineRunLogger
from utils.request_utils import with_retry

from . import converters, fetchers
from .schemas import FetchedPage, ReadPage

FETCH_RETRIES = 2
# A host's answer stands; only a dropped connection or a timeout is tried again.
NOT_RETRIED = (fetchers.RefusedByHost, fetchers.OffLimits, httpx.HTTPStatusError)


class Unread(Exception):
    def __init__(self, url: str, reason: TriedReason):
        self.url = url
        self.reason = reason
        super().__init__(f"{url}: {reason.value}")


async def read(url: str, logger: PipelineRunLogger) -> ReadPage:
    """Raises Unread with why."""
    read_plain = await _read_once(url, logger, by_browser=False)
    if not converters.is_nearly_empty(read_plain.markdown):
        return read_plain
    logger.info(f"{url}: nearly empty by plain GET, fetching again by browser")
    by_browser = await _read_once(url, logger, by_browser=True)
    if converters.is_nearly_empty(by_browser.markdown):
        logger.warning(f"{url}: nearly empty even by browser")
        raise Unread(url, TriedReason.FAILED)
    return by_browser


async def fetch(url: str, logger: PipelineRunLogger) -> FetchedPage:
    """Raises Unread with why."""
    return await _fetch(url, logger, by_browser=False)


async def _fetch(url: str, logger: PipelineRunLogger, *, by_browser: bool) -> FetchedPage:
    try:
        return await with_retry(logger, fetchers.fetch, url, by_browser=by_browser, max_retries=FETCH_RETRIES, not_retried=NOT_RETRIED)
    except fetchers.RefusedByHost as refused:
        logger.warning(f"{url}: refused with {refused.status_code}, not retried")
        raise Unread(url, TriedReason.CHALLENGED if refused.challenged else TriedReason.REFUSED) from refused
    except DisallowedByRobots as disallowed:
        logger.warning(f"{disallowed}; skipped")
        raise Unread(url, TriedReason.DISALLOWED_BY_ROBOTS) from disallowed
    except fetchers.OffLimits as off_limits:
        logger.warning(f"{off_limits}; skipped")
        raise Unread(url, TriedReason.OFF_LIMITS) from off_limits
    except httpx.HTTPError as error:
        logger.warning(f"{url}: failed, {type(error).__name__}: {error}; skipped")
        raise Unread(url, TriedReason.FAILED) from error


async def _read_once(url: str, logger: PipelineRunLogger, *, by_browser: bool) -> ReadPage:
    page = await _fetch(url, logger, by_browser=by_browser)
    try:
        # In a thread: a scan's OCR would hold the event loop for minutes.
        markdown = await asyncio.to_thread(converters.to_markdown, page)
    except converters.UnsupportedContentType as unsupported:
        logger.warning(f"{unsupported}; skipped")
        raise Unread(url, TriedReason.FAILED) from unsupported
    return ReadPage(page=page, markdown=markdown)
