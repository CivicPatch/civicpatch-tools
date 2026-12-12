"""Each url fetched as pipeline 1 would, both ways, from wherever this runs: does the host answer, and
with more than a shell? Prints one JSON line per url and way. Needs the network, so run by hand.

    python -m runners.pipeline01_governing_law_collector.fetch_check <url> [<url> ...]
"""

import asyncio
import sys
from enum import StrEnum

import httpx
from pydantic import BaseModel

import converters
import services.polite as polite
from converters.page import FetchedPage

from . import page_text
from .fetchers import RefusedByHost, browser, plain


class FetchWay(StrEnum):
    PLAIN = "plain"
    BROWSER = "browser"


class FetchStatus(StrEnum):
    OK = "ok"
    NEARLY_EMPTY = "nearly_empty"
    REFUSED = "refused"
    CHALLENGED = "challenged"
    FAILED = "failed"


class FetchCheck(BaseModel):
    url: str
    way: FetchWay
    status: FetchStatus
    detail: str


def page_check(url: str, way: FetchWay, page: FetchedPage) -> FetchCheck:
    try:
        markdown = page_text.to_markdown(page)
    except converters.UnsupportedContentType as error:
        return FetchCheck(url=url, way=way, status=FetchStatus.FAILED, detail=f"UnsupportedContentType: {error}")
    status = FetchStatus.NEARLY_EMPTY if converters.is_nearly_empty(markdown) else FetchStatus.OK
    return FetchCheck(url=url, way=way, status=status, detail=f"{len(markdown.strip())} chars from {page.url}")


def refusal_check(url: str, way: FetchWay, refused: RefusedByHost) -> FetchCheck:
    status = FetchStatus.CHALLENGED if refused.challenged else FetchStatus.REFUSED
    return FetchCheck(url=url, way=way, status=status, detail=str(refused.status_code))


async def check(url: str, way: FetchWay) -> FetchCheck:
    fetch = plain.fetch if way == FetchWay.PLAIN else browser.fetch
    try:
        page = await fetch(url)
    except RefusedByHost as refused:
        return refusal_check(url, way, refused)
    except (httpx.HTTPError, polite.OffLimits) as error:
        return FetchCheck(url=url, way=way, status=FetchStatus.FAILED, detail=f"{type(error).__name__}: {error}")
    return page_check(url, way, page)


async def main(urls: list[str]) -> None:
    # One at a time: several urls share a host, and a run would not hit it in parallel either.
    for url in urls:
        for way in FetchWay:
            print((await check(url, way)).model_dump_json(), flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
