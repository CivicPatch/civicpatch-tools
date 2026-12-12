"""Vermont's legislature: a title's parts are its chapters, each read as its full chapter, since the chapter page
lists only its sections. Any other page, a full chapter included, is read whole."""

import re
from typing import List
from urllib.parse import urlparse

from ...parts import host_of, links_off_the_page, one_per_url
from converters.page import FetchedPage
from utils.page_links import PageLink
from ..answers import Answer, LawSite, WholeLaw, listed_on_the_page, parts_or_whole

HOST = "legislature.vermont.gov"
_TITLE = re.compile(r"^/statutes/title/(\w+)$")


def answer(url: str, page: FetchedPage) -> Answer:
    match = _TITLE.match(urlparse(url).path)
    if match is None:
        return WholeLaw()
    chapter = re.compile(rf"^/statutes/chapter/{re.escape(match.group(1))}/(\w+)$")
    found: List[PageLink] = []
    for link in links_off_the_page(page):
        chapter_match = chapter.match(urlparse(link.url).path)
        if host_of(link.url) == HOST and chapter_match:
            full_chapter = f"https://{HOST}/statutes/fullchapter/{match.group(1)}/{chapter_match.group(1)}"
            found.append(PageLink(url=full_chapter, text=link.text))
    return parts_or_whole(one_per_url(found))


SITE = LawSite(contents_url=listed_on_the_page, answer=answer)
