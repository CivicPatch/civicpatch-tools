"""eCode360 (General Code): a code's chapters come from its JSON table of contents, each read as its print page,
since the ordinary page is mostly a cookie banner."""

from typing import List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel

from ...converters.ecode360 import HOST, PRINT_PATH
from ...schemas import FetchedPage
from ..answers import Answer, LawSite, NotContents, Parts

_CHAPTER = "chapter"
_RESERVED = "(Reserved)"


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
    if not code:
        return url
    return f"https://{HOST}/toc/{code}"


def answer(url: str, listing: FetchedPage) -> Answer:
    code = code_of(url)
    if not code:
        return NotContents(why="an eCode360 url naming no code")
    found = chapters(code, TocNode.model_validate_json(listing.body))
    if not found:
        return NotContents(why="eCode360 lists no chapters for this code")
    return Parts(urls=tuple(found))


def chapters(code: str, toc: TocNode) -> List[str]:
    """Every chapter with a guid but reserved ones, at any depth."""
    found: List[str] = []
    for child in toc.children:
        if child.type == _CHAPTER and child.title != _RESERVED and child.guid:
            found.append(f"https://{HOST}{PRINT_PATH}{code}?guid={child.guid}")
        found.extend(chapters(code, child))
    return found


SITE = LawSite(contents_url=contents_url, answer=answer)
