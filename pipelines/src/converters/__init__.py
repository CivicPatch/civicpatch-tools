"""A fetched or uploaded file as markdown, for every pipeline: `choose.converter_for` picks the reader by format,
and a caller with a site's own reader passes that instead. Only markdown leaves the process."""

from .choose import converter_for
from .converter import Converter, Unreadable
from .nearly_empty import is_nearly_empty
from .page import FetchedPage

__all__ = ["Converter", "FetchedPage", "UnsupportedContentType", "converter_for", "is_nearly_empty", "to_markdown"]


class UnsupportedContentType(Exception):
    pass


def to_markdown(page: FetchedPage, converter: Converter | None) -> str:
    """`converter` None: no reader takes the file."""
    if converter is None:
        raise UnsupportedContentType(f"{page.url}: no converter for {page.content_type!r}")
    try:
        return converter.to_markdown(page.body)
    except Unreadable as unreadable:
        raise UnsupportedContentType(f"{page.url}: not a readable {converter.name} ({unreadable})") from unreadable
