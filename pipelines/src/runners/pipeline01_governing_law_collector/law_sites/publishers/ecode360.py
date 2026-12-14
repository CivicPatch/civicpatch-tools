"""eCode360 (General Code): a code's chapters come from its JSON table of contents, each read as its print page,
since the ordinary page is mostly a cookie banner. A print page saved as a law (a charter that is the code's chapter
C) is the whole law. The print page's header is dropped when read: it carries today's date, which would change the
text's hash every day."""

import re
from typing import List, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from converters import html
from converters.converter import Converter
from converters.page import FetchedPage
from pydantic import BaseModel
from utils.page_links import PageLink

from ...parts import one_per_url
from ..answers import Answer, LawSite, NotContents, Parts, WholeLaw

HOST = "ecode360.com"
PRINT_PATH = "/print/"
CONTENT_ID = "content"
HEADER_CLASS = "printHeader"
_CHAPTER = "chapter"
_RESERVED = "(Reserved)"
# Workaround: its headings open on a line of their own ("<h2>\n  <a ...>Title</a>"), which reads as an empty heading and a stray line.
_TITLE_ON_THE_NEXT_LINE = re.compile(r"^(#{1,6})[ \t]*\n[ \t]*(?=\S)", re.MULTILINE)


class TocNode(BaseModel):
    type: Optional[str] = None
    title: Optional[str] = None
    guid: Optional[str] = None
    children: List["TocNode"] = []


def code_of(url: str) -> str:
    """`HO0741` in `ecode360.com/HO0741`."""
    return urlparse(url).path.strip("/").split("/")[0]


def contents_url(url: str) -> str:
    code = code_of(url)
    if not code or is_print_page(url):
        return url
    return f"https://{HOST}/toc/{code}"


def answer(url: str, listing: FetchedPage) -> Answer:
    if is_print_page(url):
        return WholeLaw()
    code = code_of(url)
    if not code:
        return NotContents(why="an eCode360 url naming no code")
    found = chapters(code, TocNode.model_validate_json(listing.body))
    if not found:
        return NotContents(why="eCode360 lists no chapters for this code")
    return Parts(links=tuple(one_per_url(found)))


def chapters(code: str, toc: TocNode) -> List[PageLink]:
    """Every chapter with a guid but reserved ones, at any depth, each with its title in the contents."""
    found: List[PageLink] = []
    for child in toc.children:
        if child.type == _CHAPTER and child.title != _RESERVED and child.guid:
            found.append(PageLink(url=f"https://{HOST}{PRINT_PATH}{code}?guid={child.guid}", text=child.title or ""))
        found.extend(chapters(code, child))
    return found


SITE = LawSite(contents_url=contents_url, answer=answer)


def is_print_page(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.netloc.lower().removeprefix("www.") == HOST and parsed.path.startswith(PRINT_PATH)


def print_page_to_markdown(body: bytes) -> str:
    soup = BeautifulSoup(body, "html.parser")
    for header in soup.find_all(class_=HEADER_CLASS):
        header.decompose()
    content = soup.find(id=CONTENT_ID)
    page = f"<html><body>{content}</body></html>".encode() if content else body
    return joined_headings(html.to_markdown(page))


def joined_headings(markdown: str) -> str:
    return _TITLE_ON_THE_NEXT_LINE.sub(r"\1 ", markdown)


# A web page, read the way this site's print page needs.
PRINT_PAGE_READER = Converter(
    name=html.CONVERTER.name, labelled=html.labelled, opens_as=html.opens_as, to_markdown=print_page_to_markdown
)
