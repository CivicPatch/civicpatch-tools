"""A PDF's text, page by page: its own text layer, or, for a scan that carries none, its pages read by `ocr`."""

import pypdfium2

from . import ocr
from .converter import Converter, Unreadable
from .nearly_empty import is_nearly_empty

PAGE_BREAK = "\n\n"
PDF_LABEL = "pdf"
# Some hosts serve a PDF as octet-stream; the file says what it is.
PDF_MAGIC = b"%PDF-"


def labelled(content_type: str) -> bool:
    return PDF_LABEL in content_type


def opens_as(body: bytes) -> bool:
    return body.startswith(PDF_MAGIC)


def to_markdown(body: bytes) -> str:
    text = text_layer(body)
    if is_nearly_empty(text):
        return ocr.to_markdown(body)
    return text


def text_layer(body: bytes) -> str:
    try:
        document = pypdfium2.PdfDocument(body)
        return PAGE_BREAK.join(page.get_textpage().get_text_range() for page in document)
    except pypdfium2.PdfiumError as error:
        raise Unreadable(str(error)) from error


CONVERTER = Converter(name="PDF", labelled=labelled, opens_as=opens_as, to_markdown=to_markdown)
