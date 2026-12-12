"""Sites whose own rule says where a law's parts are, or how a page of theirs is read: code publishers and
legislatures, one module each, found by host. A site not listed here is read by the generic path in `pick`, and
its pages by their format's reader."""

from typing import Dict, Optional

from converters import Converter

from ..parts import host_of
from .answers import Answer, LawSite, NotContents, Parts, WholeLaw
from .legislatures import california, vermont
from .publishers import amlegal, ecode360

__all__ = ["Answer", "LawSite", "NotContents", "Parts", "WholeLaw", "reader_of", "site_of"]

_BY_HOST: Dict[str, LawSite] = {
    ecode360.HOST: ecode360.SITE,
    amlegal.HOST: amlegal.SITE,
    california.HOST: california.SITE,
    vermont.HOST: vermont.SITE,
}


def site_of(url: str) -> Optional[LawSite]:
    return _BY_HOST.get(host_of(url))


def reader_of(url: str) -> Optional[Converter]:
    """None when the page is read by its format alone."""
    if ecode360.is_print_page(url):
        return ecode360.PRINT_PAGE_READER
    return None
