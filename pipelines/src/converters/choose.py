"""Which reader a file goes to, the same for a download and an upload: a label that names a format decides, and
otherwise the file's opening bytes do."""

from . import docx, html, pdf
from .converter import Converter
from .page import FetchedPage

# Label order is the precedence; files open in only one of these ways, so byte order doesn't matter.
FORMATS = (html.CONVERTER, pdf.CONVERTER, docx.CONVERTER)


def converter_for(page: FetchedPage) -> Converter | None:
    """None when no reader takes it."""
    for converter in FORMATS:
        if converter.labelled(page.content_type):
            return converter
    for converter in FORMATS:
        if converter.opens_as(page.body):
            return converter
    return None
