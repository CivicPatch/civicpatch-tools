"""California's legislature: a code's parts are its branches, each of which opens as its whole text."""

import re

from ...parts import links_off_the_page, one_per_url
from converters.page import FetchedPage
from ..answers import Answer, LawSite, WholeLaw, listed_on_the_page, parts_or_whole

HOST = "leginfo.legislature.ca.gov"
_TOC_CODE = "tocCode"
_CODE = re.compile(rf"[?&]{_TOC_CODE}=(\w+)")


def answer(url: str, page: FetchedPage) -> Answer:
    match = _CODE.search(url)
    if match is None:
        return WholeLaw()
    branch = f"codes_displayexpandedbranch.xhtml?{_TOC_CODE}={match.group(1)}&"
    return parts_or_whole(one_per_url([link.url for link in links_off_the_page(page) if branch in link.url]))


SITE = LawSite(contents_url=listed_on_the_page, answer=answer)
