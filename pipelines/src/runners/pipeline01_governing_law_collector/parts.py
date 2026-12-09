"""Which links on a law's table of contents are its parts: a fixed rule for each publisher and legislature, else
the links below or beside the table of contents. Pure: the pages come in, urls go out
(`plans/research/crawl-benchmark/2026-12-08-report.md`)."""

import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from utils.page_links import PageLink

# A law past this many parts is raised as an issue rather than fetched.
MAX_PARTS = 500
ECODE360_HOST = "ecode360.com"
ECODE360_CHAPTER = "chapter"
ECODE360_RESERVED = "(Reserved)"
AMLEGAL_HOST = "codelibrary.amlegal.com"
CALIFORNIA_HOST = "leginfo.legislature.ca.gov"
VERMONT_HOST = "legislature.vermont.gov"
TOC_CODE = "tocCode"
LINK_ID_PREFIX = "L"

_AMLEGAL_CODE = re.compile(r"^/codes/([^/]+)/latest/([^/]+)/")
_VERMONT_TITLE = re.compile(r"^/statutes/title/(\w+)$")
_CALIFORNIA_CODE = re.compile(r"[?&]tocCode=(\w+)")

Adapter = Callable[[str, List[PageLink]], List[str]]


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def is_the_page(url: str, table_of_contents: str) -> bool:
    return url.rstrip("/") == table_of_contents.rstrip("/")


def _one_per_url(urls: List[str]) -> List[str]:
    seen: Dict[str, None] = {}
    for url in urls:
        seen.setdefault(url, None)
    return list(seen)


def _path_prefixes(table_of_contents: str) -> List[str]:
    """Below the page first, then beside it: `/charter` holds `/charter/article-1`, while `/charter/index.htm`
    sits beside `/charter/article_1.htm`."""
    path = urlparse(table_of_contents).path
    below = path.rstrip("/") + "/"
    beside = path[: path.rfind("/") + 1]
    # Beside a page at the site's root is the whole site.
    if beside == "/":
        return [below]
    return [below, beside]


def under_path(table_of_contents: str, links: List[PageLink]) -> List[str]:
    host = host_of(table_of_contents)
    same_host = [link for link in links if host_of(link.url) == host and not is_the_page(link.url, table_of_contents)]
    for prefix in _path_prefixes(table_of_contents):
        under = [link.url for link in same_host if urlparse(link.url).path.startswith(prefix)]
        if under:
            return _one_per_url(under)
    return []


def amlegal_parts(table_of_contents: str, links: List[PageLink]) -> List[str]:
    """Every document of the same code: `/codes/{client}/latest/{code}/0-0-0-{id}`."""
    match = _AMLEGAL_CODE.match(urlparse(table_of_contents).path)
    if match is None:
        return []
    part = re.compile(rf"^/codes/{re.escape(match.group(1))}/latest/{re.escape(match.group(2))}/0-0-0-\d+$")
    found = [
        link.url
        for link in links
        if host_of(link.url) == AMLEGAL_HOST and part.match(urlparse(link.url).path) and not is_the_page(link.url, table_of_contents)
    ]
    return _one_per_url(found)


def california_parts(table_of_contents: str, links: List[PageLink]) -> List[str]:
    """Each branch of the same code, which opens as its whole text."""
    match = _CALIFORNIA_CODE.search(table_of_contents)
    if match is None:
        return []
    branch = f"codes_displayexpandedbranch.xhtml?{TOC_CODE}={match.group(1)}&"
    return _one_per_url([link.url for link in links if branch in link.url])


def vermont_parts(table_of_contents: str, links: List[PageLink]) -> List[str]:
    """A title's chapters, each as its full chapter: the chapter page lists only its sections."""
    match = _VERMONT_TITLE.match(urlparse(table_of_contents).path)
    if match is None:
        return []
    chapter = re.compile(rf"^/statutes/chapter/{re.escape(match.group(1))}/(\w+)$")
    found: List[str] = []
    for link in links:
        chapter_match = chapter.match(urlparse(link.url).path)
        if host_of(link.url) == VERMONT_HOST and chapter_match:
            found.append(f"https://{VERMONT_HOST}/statutes/fullchapter/{match.group(1)}/{chapter_match.group(1)}")
    return _one_per_url(found)


LINK_ADAPTERS: Dict[str, Adapter] = {
    AMLEGAL_HOST: amlegal_parts,
    CALIFORNIA_HOST: california_parts,
    VERMONT_HOST: vermont_parts,
}


def link_adapter(table_of_contents: str) -> Optional[Adapter]:
    return LINK_ADAPTERS.get(host_of(table_of_contents))


def ecode360_code(table_of_contents: str) -> Optional[str]:
    """The code's id, `HO0741` in `ecode360.com/HO0741`; None off eCode360."""
    if host_of(table_of_contents) != ECODE360_HOST:
        return None
    segment = urlparse(table_of_contents).path.strip("/").split("/")[0]
    return segment or None


def ecode360_toc_url(code: str) -> str:
    return f"https://{ECODE360_HOST}/toc/{code}"


def ecode360_parts(code: str, toc: Dict[str, Any]) -> List[str]:
    """Every chapter but reserved ones, at any depth, as its print page: the ordinary page is mostly a cookie banner."""
    parts: List[str] = []
    for child in toc.get("children") or []:
        if child.get("type") == ECODE360_CHAPTER and child.get("title") != ECODE360_RESERVED:
            parts.append(f"https://{ECODE360_HOST}/print/{code}?guid={child['guid']}")
        parts.extend(ecode360_parts(code, child))
    return parts


def link_id(index: int) -> str:
    """Not the list index: shown one, a model answers with a section number instead."""
    return f"{LINK_ID_PREFIX}{index:04d}"


def link_lines(links: List[PageLink]) -> str:
    return "\n".join(f"{link_id(index)}\t{link.url}\t{link.text[:100]}" for index, link in enumerate(links))


def links_named(ids: List[str], links: List[PageLink]) -> List[str]:
    """An id the list doesn't hold is dropped."""
    by_id = {link_id(index): link.url for index, link in enumerate(links)}
    return _one_per_url([by_id[name] for name in ids if name in by_id])


def is_runaway_pick(picked: int, shown: int) -> bool:
    """A model answer naming most of the links it was shown picked the menus too."""
    return shown > 0 and picked * 2 > shown
