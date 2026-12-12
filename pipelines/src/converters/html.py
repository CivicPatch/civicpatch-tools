import re

import trafilatura

from .converter import Converter

# Trafilatura keeps some inline formatting as literal tags: Barre town's charter has <u>Notes</u>.
_LEFTOVER_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(\s[^<>]*)?>")
HTML_LABEL = "html"
# A saved page may open with a byte-order mark, blank lines or comments ("saved from url") before its first tag.
_HTML_START = re.compile(
    rb"^(?:\xef\xbb\xbf)?(?:\s|<!--.*?-->)*<(?:!doctype\s+html|html)[\s>]", re.IGNORECASE | re.DOTALL
)
# Only a file's opening is looked at: a page's first tag comes well before this.
HTML_START_BYTES = 4096


def labelled(content_type: str) -> bool:
    return HTML_LABEL in content_type


def opens_as(body: bytes) -> bool:
    return _HTML_START.match(body[:HTML_START_BYTES]) is not None


def to_markdown(body: bytes) -> str:
    """The page's content as markdown: navigation and footers dropped, headings, tables and
    in-content links kept, any leftover tag dropped with its words kept. Compared on six legal
    pages (2026-10-18): every section kept."""
    markdown = trafilatura.extract(
        body,
        output_format="markdown",
        include_links=True,
        include_tables=True,
        include_formatting=True,
        favor_recall=True,
    ) or ""
    return _LEFTOVER_TAG.sub("", markdown)

CONVERTER = Converter(name="web page", labelled=labelled, opens_as=opens_as, to_markdown=to_markdown)
