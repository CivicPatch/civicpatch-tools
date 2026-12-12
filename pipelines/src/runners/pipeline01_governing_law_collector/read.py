"""Reading a url as pipeline 1 does: a plain GET, the browser once when the page came back nearly empty, a 429
asked again when the host says when, and a host's refusal kept as the reason nothing was read."""

import asyncio
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Optional

import httpx
from services.polite import MAX_PAUSE_SECONDS, DisallowedByRobots
from shared.utils.run_reports import TriedReason
from utils.log_utils import PipelineRunLogger
from utils.request_utils import retry_after_seconds, with_retry

import converters
from converters.page import FetchedPage

from . import fetchers, page_text
from .schemas import ReadPage

FETCH_RETRIES = 2
# Asked again only as long as a 429's host said to wait; each ask has its own FETCH_RETRIES.
RATE_LIMIT_RETRIES = 2
# A host's answer stands, but for a 429 that says when; only a dropped connection or a timeout is tried again.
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


async def read_file(file: FetchedPage, logger: PipelineRunLogger) -> ReadPage:
    """A file a person uploaded for a law, converted as a download would be. Raises Unread with why."""
    converted = await _converted(file.url, file, logger)
    if converters.is_nearly_empty(converted.markdown):
        logger.warning(f"{file.url}: the uploaded file is nearly empty")
        raise Unread(file.url, TriedReason.FAILED)
    return converted


async def fetch(url: str, logger: PipelineRunLogger) -> FetchedPage:
    """Raises Unread with why."""
    return await _fetch(url, logger, by_browser=False)


async def _fetch(url: str, logger: PipelineRunLogger, *, by_browser: bool) -> FetchedPage:
    try:
        return await _fetch_when_allowed(url, logger, by_browser=by_browser)
    except fetchers.RefusedByHost as refused:
        logger.warning(f"{url}: refused with {refused.status_code}")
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
    return await _converted(url, page, logger)


async def _converted(url: str, page: FetchedPage, logger: PipelineRunLogger) -> ReadPage:
    try:
        # In a thread: a scan's OCR would hold the event loop for minutes.
        markdown = await asyncio.to_thread(page_text.to_markdown, page)
    except converters.UnsupportedContentType as unsupported:
        logger.warning(f"{unsupported}; skipped")
        raise Unread(url, TriedReason.FAILED) from unsupported
    return ReadPage(page=page, markdown=markdown)


async def _fetch_when_allowed(url: str, logger: PipelineRunLogger, *, by_browser: bool) -> FetchedPage:
    for _ in range(RATE_LIMIT_RETRIES):
        try:
            return await _fetch_once(url, logger, by_browser=by_browser)
        except fetchers.RefusedByHost as refused:
            wait = retry_wait_seconds(refused, datetime.now(timezone.utc))
            if wait is None:
                raise
            logger.warning(f"{url}: refused with {refused.status_code}, asking again in {wait:.0f}s as the host said")
            await asyncio.sleep(wait)
    return await _fetch_once(url, logger, by_browser=by_browser)


async def _fetch_once(url: str, logger: PipelineRunLogger, *, by_browser: bool) -> FetchedPage:
    return await with_retry(logger, fetchers.fetch, url, by_browser=by_browser, max_retries=FETCH_RETRIES, not_retried=NOT_RETRIED)


def retry_wait_seconds(refused: fetchers.RefusedByHost, now: datetime) -> Optional[float]:
    """How long a 429's host said to wait; None when it didn't say, or said longer than any pause we keep."""
    if refused.status_code != HTTPStatus.TOO_MANY_REQUESTS or refused.retry_after is None:
        return None
    wait = retry_after_seconds(refused.retry_after, now)
    if wait is None or wait > MAX_PAUSE_SECONDS:
        return None
    return wait
