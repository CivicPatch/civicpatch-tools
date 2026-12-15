import re
from typing import List

from bs4 import BeautifulSoup, Tag
from markdownify import ATX, markdownify

from .converter import Converter, Unreadable

CHROME_TAGS = ["script", "style", "nav", "header", "footer", "aside", "form"]
MAIN_TAG = "main"
ARTICLE_TAG = "article"
BODY_TAG = "body"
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
    soup = BeautifulSoup(body, "html.parser")
    for chrome in soup.find_all(CHROME_TAGS):
        chrome.decompose()
    html = "".join(str(element) for element in _content(soup))
    try:
        return markdownify(html, heading_style=ATX, escape_underscores=False).strip()
    except RecursionError as too_deep:
        raise Unreadable("nested past the recursion limit") from too_deep


def _content(soup: BeautifulSoup) -> List[Tag]:
    main = soup.find(MAIN_TAG)
    if isinstance(main, Tag):
        return [main]
    articles = [
        article for article in soup.find_all(ARTICLE_TAG)
        if isinstance(article, Tag) and article.find_parent(ARTICLE_TAG) is None
    ]
    if articles:
        return articles
    body = soup.find(BODY_TAG)
    if isinstance(body, Tag):
        return [body]
    return [soup]


CONVERTER = Converter(name="web page", labelled=labelled, opens_as=opens_as, to_markdown=to_markdown)
