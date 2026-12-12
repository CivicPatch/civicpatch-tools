"""A Word file's text, a paragraph a line, its heading styles as markdown headings. Only .docx, whose text is
`word/document.xml` in a zip; an older binary .doc has no converter."""

import io
import re
import zipfile
from xml.etree import ElementTree

from shared.utils.file_limits import MAX_FILE_BYTES

from .converter import Converter, Unreadable

DOCUMENT_PART = "word/document.xml"
ZIP_MAGIC = b"PK\x03\x04"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# Word's built-in styles: "Heading1" to "Heading6", and "Title" for the document's own.
_HEADING_STYLE = re.compile(r"^Heading([1-6])$")
_TITLE_STYLE = "Title"
PARAGRAPH_BREAK = "\n\n"
WORD_COMPRESSIONS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)


DOCX_LABEL = "wordprocessingml"


def labelled(content_type: str) -> bool:
    return DOCX_LABEL in content_type


def opens_as(body: bytes) -> bool:
    if not body.startswith(ZIP_MAGIC):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            return DOCUMENT_PART in archive.namelist()
    except zipfile.BadZipFile:
        return False


def to_markdown(body: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            info = archive.getinfo(DOCUMENT_PART)
            # zipfile inflates deflate a chunk at a time and stops at the declared size; bzip2 and LZMA it inflates whole.
            if info.compress_type not in WORD_COMPRESSIONS:
                raise Unreadable(f"{DOCUMENT_PART} is compressed in a way Word never writes")
            if info.file_size > MAX_FILE_BYTES:
                raise Unreadable(f"{DOCUMENT_PART} unpacks past {MAX_FILE_BYTES} bytes")
            document = ElementTree.fromstring(archive.read(DOCUMENT_PART))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise Unreadable(str(error)) from error
    lines = [paragraph_line(paragraph) for paragraph in document.iter(f"{_W}p")]
    return PARAGRAPH_BREAK.join(line for line in lines if line.strip())


def paragraph_line(paragraph: ElementTree.Element) -> str:
    text = paragraph_text(paragraph)
    level = heading_level(paragraph)
    if level == 0:
        return text
    return f"{'#' * level} {text}"


def paragraph_text(paragraph: ElementTree.Element) -> str:
    parts: list[str] = []
    for element in paragraph.iter():
        if element.tag == f"{_W}t":
            parts.append(element.text or "")
        elif element.tag == f"{_W}tab":
            parts.append("\t")
        elif element.tag == f"{_W}br":
            parts.append("\n")
    return "".join(parts)


def heading_level(paragraph: ElementTree.Element) -> int:
    """0 for a paragraph that is no heading."""
    style = paragraph.find(f"{_W}pPr/{_W}pStyle")
    if style is None:
        return 0
    name = style.get(f"{_W}val", "")
    if name == _TITLE_STYLE:
        return 1
    match = _HEADING_STYLE.match(name)
    if match is None:
        return 0
    return int(match.group(1))


CONVERTER = Converter(name="Word file", labelled=labelled, opens_as=opens_as, to_markdown=to_markdown)
