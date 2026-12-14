"""Constraint: a refusal stands and no other way is tried, as a verified bot must."""

from . import browser, plain
from .plain import RefusedByHost
from services.polite import DisallowedByRobots, OffLimits
from converters.page import FetchedPage

__all__ = ["OffLimits", "RefusedByHost", "fetch"]


async def fetch(url: str, by_browser: bool) -> FetchedPage:
    if by_browser:
        return await browser.fetch(url)
    return await plain.fetch(url)
