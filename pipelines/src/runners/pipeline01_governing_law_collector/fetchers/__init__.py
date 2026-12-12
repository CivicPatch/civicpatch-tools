"""Turning a url into raw bytes. A plain GET first; the browser when the plain page turned out nearly
empty, or once when any host answers 403. Every other refusal stands: no other way is tried."""

from http import HTTPStatus

from . import browser, plain
from .plain import RefusedByHost
from services.polite import DisallowedByRobots, OffLimits
from converters.page import FetchedPage

__all__ = ["OffLimits", "RefusedByHost", "fetch", "fetch_plain_first"]

async def fetch_plain_first(url: str) -> FetchedPage:
    try:
        return await plain.fetch(url)
    except RefusedByHost as refused:
        # A place's own 403 too: the browser got 9 of 20 refused Oregon sites back (2026-11-05 probe).
        if refused.status_code != HTTPStatus.FORBIDDEN:
            raise
        return await browser.fetch(refused.url)


async def fetch(url: str, by_browser: bool) -> FetchedPage:
    if by_browser:
        return await browser.fetch(url)
    return await fetch_plain_first(url)
