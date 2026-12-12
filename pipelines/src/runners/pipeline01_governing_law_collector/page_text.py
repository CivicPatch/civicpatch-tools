"""A page's text as pipeline 1 reads it: a law site's own reader where it has one, else its format's."""

import converters
from converters.page import FetchedPage

from . import law_sites


def to_markdown(page: FetchedPage) -> str:
    return converters.to_markdown(page, law_sites.reader_of(page.url) or converters.converter_for(page))
