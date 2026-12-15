"""Pages to markdown: real statute text (public domain) inside made-up site chrome, so every
section must survive and the chrome must not. No HTML out."""

import io
import re
import sys
import zipfile
from pathlib import Path

import pytest
from converters import UnsupportedContentType, converter_for, docx, is_nearly_empty
from converters import to_markdown as converted
from converters.ocr import reading_order, rejoined_words
from converters.page import FetchedPage

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).parent / "fixtures"
_HTML_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(\s[^<>]*)?>")


def to_markdown(page: FetchedPage) -> str:
    return converted(page, converter_for(page))


def _page(name: str, content_type: str = "text/html; charset=utf-8") -> FetchedPage:
    return FetchedPage(url=f"https://example.gov/{name}", content_type=content_type, body=(FIXTURES / name).read_bytes(), by_browser=False)


def test_a_vermont_chapter_keeps_every_section_and_no_markup():
    markdown = to_markdown(_page("vt_24_vsa_chapter_39.html"))

    assert len(set(re.findall(r"§ (13\d\d)\.", markdown))) == 21
    assert "a presiding officer, a clerk, five trustees" in markdown
    assert not _HTML_TAG.search(markdown)
    assert not is_nearly_empty(markdown)


def test_a_short_statute_is_kept_whole_and_its_site_chrome_dropped():
    """MCL 61.1 is one sentence; the page around it is navigation and a footer."""
    markdown = to_markdown(_page("mi_mcl_61_1.html"))

    assert "This act is the charter for all villages incorporated under this act." in markdown
    assert "Acceptable Use Policy" not in markdown
    assert not _HTML_TAG.search(markdown)


def test_a_script_rendered_shell_is_nearly_empty():
    shell = FetchedPage(
        url="https://example.gov/app", content_type="text/html",
        body=b"<html><head><script src='app.js'></script></head><body><div id='root'></div></body></html>",
        by_browser=False,
    )

    assert is_nearly_empty(to_markdown(shell))


def test_a_pdfs_text_is_read_page_by_page():
    markdown = to_markdown(_page("charter_page.pdf", content_type="application/pdf"))

    assert "Charter of the Town of Stowe" in markdown
    assert "The Town Council consists of a mayor and four councilors." in markdown


def test_a_pdf_served_as_octet_stream_is_known_by_its_first_bytes():
    markdown = to_markdown(_page("charter_page.pdf", content_type="application/octet-stream"))

    assert "Charter of the Town of Stowe" in markdown


def test_a_pdf_page_with_nothing_on_it_stays_nearly_empty_after_ocr():
    assert is_nearly_empty(to_markdown(_page("scanned_page.pdf", content_type="application/pdf")))


def test_a_scanned_charter_page_is_read_by_ocr():
    """Gold Beach's charter, page 2: a photocopy with no text layer."""
    markdown = to_markdown(_page("scanned_charter_page.pdf", content_type="application/pdf"))
    joined = " ".join(markdown.split())

    assert "composed of five councilors elected from the city at large" in joined
    assert "Section 9. THE MAYOR." in joined


def test_ocr_reads_a_page_top_to_bottom_then_left_to_right():
    box = lambda x, y: [[x, y], [x + 10, y], [x + 10, y + 10], [x, y + 10]]

    assert reading_order([(box(300, 102), "B"), (box(10, 400), "C"), (box(10, 100), "A")]) == "A\nB\nC"


def test_a_file_pdfium_cannot_open_has_no_converter():
    with pytest.raises(UnsupportedContentType):
        to_markdown(FetchedPage(url="https://example.gov/c.pdf", content_type="application/pdf", body=b"%PDF-1.7", by_browser=False))


def test_a_pdf_that_opens_but_whose_page_will_not_load_has_no_converter():
    with pytest.raises(UnsupportedContentType):
        to_markdown(_page("broken_page.pdf", content_type="application/pdf"))


def test_an_unknown_content_type_has_no_converter():
    with pytest.raises(UnsupportedContentType):
        to_markdown(FetchedPage(url="https://example.gov/c.zip", content_type="application/zip", body=b"PK", by_browser=False))


def _html(body: str) -> FetchedPage:
    return FetchedPage(url="https://example.gov/charter", content_type="text/html", body=f"<html><body>{body}</body></html>".encode(), by_browser=False)


def test_a_main_element_is_converted_alone():
    markdown = to_markdown(_html("<p>Site banner</p><main><p>§ 101. Corporate existence retained.</p></main>"))

    assert "§ 101. Corporate existence retained." in markdown
    assert "Site banner" not in markdown


def test_with_no_main_every_article_is_converted():
    markdown = to_markdown(_html("<p>Site banner</p><article><p>§ 101. First.</p></article><article><p>§ 102. Second.</p></article>"))

    assert "§ 101. First." in markdown
    assert "§ 102. Second." in markdown
    assert "Site banner" not in markdown


def test_an_article_inside_an_article_is_converted_once():
    markdown = to_markdown(_html("<article><p>§ 101. Outer.</p><article><p>§ 102. Inner.</p></article></article>"))

    assert markdown.count("§ 102. Inner.") == 1


def test_a_page_nested_past_the_recursion_limit_has_no_converter():
    depth = sys.getrecursionlimit()
    with pytest.raises(UnsupportedContentType):
        to_markdown(_html("<div>" * depth + "<p>§ 101.</p>" + "</div>" * depth))


def test_with_no_main_or_article_the_body_is_converted():
    assert "§ 101. Corporate existence retained." in to_markdown(_html("<div><p>§ 101. Corporate existence retained.</p></div>"))


def test_site_chrome_is_dropped_by_tag_name():
    chrome = "".join(f"<{tag}>chrome {tag}</{tag}>" for tag in ["script", "style", "nav", "header", "footer", "aside", "form"])

    markdown = to_markdown(_html(f"<main>{chrome}<p>§ 101. Kept.</p></main>"))

    assert "chrome" not in markdown
    assert "§ 101. Kept." in markdown


def test_headings_tables_and_links_become_markdown_and_inline_tags_leave_their_words():
    markdown = to_markdown(_html(
        "<main><h2>Chapter 1</h2><table><tr><th>Ward</th></tr><tr><td>One</td></tr></table>"
        "<p><a href='https://example.gov/41-8'>RSA 41:8</a> <u>Notes</u></p></main>"
    ))

    assert "## Chapter 1" in markdown
    assert "| Ward |" in markdown
    assert "[RSA 41:8](https://example.gov/41-8)" in markdown
    assert "Notes" in markdown
    assert not _HTML_TAG.search(markdown)


def test_ocr_rejoins_a_word_a_scanned_line_broke():
    """Pipeline 2 quotes "commences", and checks the quote against this text."""
    assert rejoined_words("of office com-\nmences on November 15") == "of office commences on November 15"
    assert rejoined_words("ninety-\n nine and a\n- list") == "ninety-\n nine and a\n- list"


_WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _docx(paragraphs: str) -> bytes:
    """A Word file holding only its document part, as Word writes it."""
    document = f'<?xml version="1.0"?><w:document xmlns:w="{_WORD_NAMESPACE}"><w:body>{paragraphs}</w:body></w:document>'
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("[Content_Types].xml", "<Types/>")
        zipped.writestr("word/document.xml", document)
    return archive.getvalue()


def _paragraph(text: str, style: str | None = None) -> str:
    properties = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{properties}<w:r><w:t>{text}</w:t></w:r></w:p>"


_CHARTER_DOCX = _docx(
    _paragraph("Charter of the Town of Stowe", "Title")
    + _paragraph("Article I. Corporate Existence", "Heading1")
    + _paragraph("Section 1. The Town Council consists of a mayor and four councilors.")
    + "<w:p><w:r><w:t>Section 2.</w:t><w:tab/><w:t>Terms are two years.</w:t><w:br/><w:t>Elections are in March.</w:t></w:r></w:p>"
    + _paragraph("", None)
)


def _upload(body: bytes, content_type: str) -> FetchedPage:
    return FetchedPage(url="https://stowe.gov/charter", content_type=content_type, body=body, by_browser=False)


def test_a_word_files_headings_become_markdown_headings_and_each_paragraph_a_line():
    markdown = to_markdown(_upload(_CHARTER_DOCX, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))

    assert markdown == (
        "# Charter of the Town of Stowe\n\n"
        "# Article I. Corporate Existence\n\n"
        "Section 1. The Town Council consists of a mayor and four councilors.\n\n"
        "Section 2.\tTerms are two years.\nElections are in March."
    )


def test_a_word_file_sent_as_octet_stream_is_known_by_its_bytes():
    markdown = to_markdown(_upload(_CHARTER_DOCX, "application/octet-stream"))

    assert "Section 1. The Town Council consists of a mayor and four councilors." in markdown


def test_a_zip_that_is_no_word_file_has_no_converter():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("charter.txt", "Charter of the Town of Stowe")

    with pytest.raises(UnsupportedContentType, match="no converter"):
        to_markdown(_upload(archive.getvalue(), "application/zip"))


def test_a_word_file_whose_document_will_not_parse_has_no_converter():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("word/document.xml", "<w:document")

    with pytest.raises(UnsupportedContentType, match="not a readable Word file"):
        to_markdown(_upload(archive.getvalue(), "application/octet-stream"))


def test_a_word_file_whose_document_unpacks_past_the_cap_is_refused_unread(monkeypatch):
    monkeypatch.setattr(docx, "MAX_FILE_BYTES", 10)
    monkeypatch.setattr(zipfile.ZipFile, "read", lambda *args: pytest.fail("read the oversized part"))

    with pytest.raises(UnsupportedContentType, match="not a readable Word file"):
        to_markdown(_upload(_CHARTER_DOCX, "application/octet-stream"))


def test_a_word_file_whose_document_is_bzip2_compressed_is_refused_unread(monkeypatch):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_BZIP2) as zipped:
        zipped.writestr("word/document.xml", "<w:document/>")
    monkeypatch.setattr(zipfile.ZipFile, "read", lambda *args: pytest.fail("read a part Word never writes"))

    with pytest.raises(UnsupportedContentType, match="not a readable Word file"):
        to_markdown(_upload(archive.getvalue(), "application/octet-stream"))


def test_a_saved_page_sent_as_octet_stream_is_read_as_a_page():
    page = FetchedPage(
        url="https://example.gov/charter",
        content_type="application/octet-stream",
        body=(FIXTURES / "vt_24_vsa_chapter_39.html").read_bytes(),
        by_browser=False,
    )

    assert to_markdown(page) == to_markdown(_page("vt_24_vsa_chapter_39.html"))


def test_an_old_binary_word_file_has_no_converter():
    with pytest.raises(UnsupportedContentType, match="no converter"):
        to_markdown(_upload(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 a .doc file", "application/msword"))
