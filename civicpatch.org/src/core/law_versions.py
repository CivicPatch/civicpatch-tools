import re

CONTENT_TYPE = "text/markdown"

# A tag with a name, closing or not: what a page stripped to its text never contains.
_HTML_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(\s[^<>]*)?>")


def carries_html(text: str) -> bool:
    return _HTML_TAG.search(text) is not None
