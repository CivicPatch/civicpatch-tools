"""Sites whose own rule says where a law's parts are: code publishers and legislatures, one module each, found
by host. A site not listed here is read by the generic path in `pick`."""

from typing import Dict, Optional

from ..parts import host_of
from .answers import Answer, LawSite, NotContents, Parts, WholeLaw
from .legislatures import california, vermont
from .publishers import amlegal, ecode360

__all__ = ["Answer", "LawSite", "NotContents", "Parts", "WholeLaw", "site_of"]

_BY_HOST: Dict[str, LawSite] = {
    ecode360.HOST: ecode360.SITE,
    amlegal.HOST: amlegal.SITE,
    california.HOST: california.SITE,
    vermont.HOST: vermont.SITE,
}


def site_of(url: str) -> Optional[LawSite]:
    return _BY_HOST.get(host_of(url))
