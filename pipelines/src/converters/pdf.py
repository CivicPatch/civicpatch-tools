import io
from functools import cache

import pypdfium2
from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.io import DocumentStream

from . import ocr
from .converter import Converter, Unreadable
from .nearly_empty import is_nearly_empty

PAGE_BREAK = "\n\n"
PDF_LABEL = "pdf"
# Some hosts serve a PDF as octet-stream; the file says what it is.
PDF_MAGIC = b"%PDF-"
_DOCUMENT_NAME = "law.pdf"
# Constraint: docling gives up past this; it must stay well under pipeline 1's run cap.
DOCLING_TIMEOUT_SECONDS = 600


def labelled(content_type: str) -> bool:
    return PDF_LABEL in content_type


def opens_as(body: bytes) -> bool:
    return body.startswith(PDF_MAGIC)


def to_markdown(body: bytes) -> str:
    text = layout_text(body)
    if not is_nearly_empty(text):
        return text
    text = text_layer(body)
    if is_nearly_empty(text):
        return ocr.to_markdown(body)
    return text


def layout_text(body: bytes) -> str:
    source = DocumentStream(name=_DOCUMENT_NAME, stream=io.BytesIO(body))
    result = _docling().convert(source, raises_on_error=False)
    if result.status != ConversionStatus.SUCCESS:
        return ""
    # Constraint: unescaped, since quotes are checked against the law's own characters.
    return result.document.export_to_markdown(
        escape_html=False, escape_underscores=False, traverse_pictures=True, image_placeholder=""
    )


def text_layer(body: bytes) -> str:
    try:
        document = pypdfium2.PdfDocument(body)
        return PAGE_BREAK.join(page.get_textpage().get_text_range() for page in document)
    except pypdfium2.PdfiumError as error:
        raise Unreadable(str(error)) from error


# Constraint: loading the layout models takes seconds, so one converter serves the process.
@cache
def _docling() -> DocumentConverter:
    options = PdfPipelineOptions(do_ocr=False, document_timeout=DOCLING_TIMEOUT_SECONDS)
    # Constraint: PDF only, so an image or Word body fails rather than taking another path.
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF], format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


CONVERTER = Converter(name="PDF", labelled=labelled, opens_as=opens_as, to_markdown=to_markdown)
