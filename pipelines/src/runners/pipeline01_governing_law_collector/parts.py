"""The link helpers `pick` and `law_sites` share, and the generic rule for a site without its own: the links below
or beside the table of contents. Pure: the pages come in, the parts' links go out, in the table of contents' order
(`plans/research/crawl-benchmark/2026-12-08-report.md`)."""

from typing import Dict, List
from urllib.parse import urlparse

from utils.page_links import PageLink, page_links

from converters.page import FetchedPage

# A law past this many parts is raised as an issue rather than fetched.
MAX_PARTS = 500
LINK_ID_PREFIX = "L"


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def is_the_page(url: str, table_of_contents: str) -> bool:
    return url.rstrip("/") == table_of_contents.rstrip("/")


def one_per_url(links: List[PageLink]) -> List[PageLink]:
    seen: Dict[str, PageLink] = {}
    for link in links:
        seen.setdefault(link.url, link)
    return list(seen.values())


def part_name(link: PageLink) -> str | None:
    """A part's title is its link's text; a link without text, an icon, leaves it untitled."""
    return link.text.strip() or None


def links_off_the_page(page: FetchedPage) -> List[PageLink]:
    return [link for link in page_links(page.body, page.url) if not is_the_page(link.url, page.url)]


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


def under_path(table_of_contents: str, links: List[PageLink]) -> List[PageLink]:
    host = host_of(table_of_contents)
    same_host = [link for link in links if host_of(link.url) == host and not is_the_page(link.url, table_of_contents)]
    for prefix in _path_prefixes(table_of_contents):
        under = [link for link in same_host if urlparse(link.url).path.startswith(prefix)]
        if under:
            return one_per_url(under)
    return []


def link_id(index: int) -> str:
    """Not the list index: shown one, a model answers with a section number instead."""
    return f"{LINK_ID_PREFIX}{index:04d}"


def link_lines(links: List[PageLink]) -> str:
    return "\n".join(f"{link_id(index)}\t{link.url}\t{link.text[:100]}" for index, link in enumerate(links))


def links_named(ids: List[str], links: List[PageLink]) -> List[PageLink]:
    """An id the list doesn't hold is dropped."""
    by_id = {link_id(index): link for index, link in enumerate(links)}
    return one_per_url([by_id[name] for name in ids if name in by_id])
