"""What a law site's own rule says of a page: its parts, that it is the whole law, or that it is no law's table
of contents."""

from dataclasses import dataclass
from typing import Callable, List, Tuple

from pydantic import BaseModel, ConfigDict

from converters.page import FetchedPage


class Parts(BaseModel):
    model_config = ConfigDict(frozen=True)

    urls: Tuple[str, ...]


class WholeLaw(BaseModel):
    model_config = ConfigDict(frozen=True)


class NotContents(BaseModel):
    model_config = ConfigDict(frozen=True)

    why: str


Answer = Parts | WholeLaw | NotContents


@dataclass(frozen=True)
class LawSite:
    """Two pure functions, so not a model: where the site lists a law's parts, and what that listing says."""

    # Returns its input when the page itself is the listing.
    contents_url: Callable[[str], str]
    # Raises ValueError when the listing can't be read.
    answer: Callable[[str, FetchedPage], Answer]


def listed_on_the_page(url: str) -> str:
    return url


def parts_or_whole(urls: List[str]) -> Answer:
    if not urls:
        return WholeLaw()
    return Parts(urls=tuple(urls))
