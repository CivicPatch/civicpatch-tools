"""Which reader a file goes to, the same for a download and an upload: its label when that names a format, else
its opening bytes."""

import io
import zipfile

import pytest
from converters import docx, html, pdf
from converters.choose import converter_for
from converters.page import FetchedPage

pytestmark = pytest.mark.unit

OCTET_STREAM = "application/octet-stream"
DOCX_LABEL = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _page(body: bytes, content_type: str) -> FetchedPage:
    return FetchedPage(url="https://example.gov/charter", content_type=content_type, body=body, by_browser=False)


def _docx() -> bytes:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("word/document.xml", "<w:document/>")
    return archive.getvalue()


@pytest.mark.parametrize(
    "body,content_type,converter",
    [
        (b"anything", "text/html; charset=utf-8", html.CONVERTER),
        (b"anything", "application/pdf", pdf.CONVERTER),
        (b"anything", DOCX_LABEL, docx.CONVERTER),
        (b"%PDF-1.7 the charter", "text/html", html.CONVERTER),
    ],
)
def test_a_label_that_names_a_format_decides(body, content_type, converter):
    assert converter_for(_page(body, content_type)) is converter


@pytest.mark.parametrize(
    "body,converter",
    [
        (b"%PDF-1.7 the charter", pdf.CONVERTER),
        (_docx(), docx.CONVERTER),
        (b"<!DOCTYPE html>\n<html><body>Charter</body></html>", html.CONVERTER),
        (b"\xef\xbb\xbf\n  <html lang=\"en\">", html.CONVERTER),
        (b"<!-- saved from url=(0047)https://library.municode.com/ca/fresno -->\n<!DOCTYPE HTML>", html.CONVERTER),
    ],
)
def test_a_file_with_no_label_goes_by_its_opening_bytes(body, converter):
    assert converter_for(_page(body, OCTET_STREAM)) is converter


@pytest.mark.parametrize(
    "body",
    [
        b"<htmlish>not a page</htmlish>",
        b"Charter of the Town of Stowe <html>",
        b"PK\x03\x04 not a zip",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 a .doc file",
        b" " * 5000 + b"<html>",
    ],
)
def test_a_file_whose_label_and_opening_name_no_format_has_no_reader(body):
    assert converter_for(_page(body, OCTET_STREAM)) is None

