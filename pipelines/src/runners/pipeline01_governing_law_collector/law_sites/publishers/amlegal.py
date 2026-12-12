"""American Legal Publishing: a code's parts are its documents, `/codes/{client}/latest/{code}/0-0-0-{id}`. A page
outside any code, such as `/codes/{client}/latest/overview`, lists codes, never a law's text."""

import re
from urllib.parse import urlparse

from ...parts import host_of, links_off_the_page, one_per_url
from converters.page import FetchedPage
from ..answers import Answer, LawSite, NotContents, listed_on_the_page, parts_or_whole

HOST = "codelibrary.amlegal.com"
_CODE = re.compile(r"^/codes/([^/]+)/latest/([^/]+)(/|$)")
_OVERVIEW = "overview"


def answer(url: str, page: FetchedPage) -> Answer:
    match = _CODE.match(urlparse(url).path)
    if match is None or match.group(2) == _OVERVIEW:
        return NotContents(why="an American Legal overview of a client's codes, not a law's table of contents")
    document = re.compile(rf"^/codes/{re.escape(match.group(1))}/latest/{re.escape(match.group(2))}/0-0-0-\d+$")
    found = [
        link.url
        for link in links_off_the_page(page)
        if host_of(link.url) == HOST and document.match(urlparse(link.url).path)
    ]
    return parts_or_whole(one_per_url(found))


SITE = LawSite(contents_url=listed_on_the_page, answer=answer)
