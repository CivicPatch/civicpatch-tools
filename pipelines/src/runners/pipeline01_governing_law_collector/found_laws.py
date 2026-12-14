import re
from typing import List

from pydantic import BaseModel, ConfigDict
from shared.schemas import CollectedLaw, Law, LawKind

from . import parts
from .schemas import LawParts

_PREFIX = re.compile(r"^(part|subpart|chapter|appendix|article)\s+[\w.-]+\s*[:.\-–—]?\s*", re.IGNORECASE)
# Constraint: the whole title, so "Charter Boats" is not a charter.
_CHARTER_TITLE = re.compile(
    r"^(the |revised |home rule |city |town |village )*charter"
    r"( of (the )?(city|town|village) of [a-z .'-]+)?(,? \d{4})?$"
)


def is_charter_title(title: str) -> bool:
    name = _PREFIX.sub("", title.strip()).lower()
    return _CHARTER_TITLE.match(name) is not None


class CharterChapters(BaseModel):
    """Invariant: more than one is for a person to settle, so none is saved."""

    model_config = ConfigDict(frozen=True)

    found: List[Law]

    @property
    def ambiguous(self) -> bool:
        return len(self.found) > 1

    @property
    def saved(self) -> List[Law]:
        if self.ambiguous:
            return []
        return self.found


def charter_chapters(laws: List[CollectedLaw], found: List[LawParts]) -> CharterChapters:
    for law in laws:
        if law.kind == LawKind.CHARTER:
            return CharterChapters(found=[])
    chapters: List[Law] = []
    for law_parts in found:
        if law_parts.law.kind != LawKind.CODE:
            continue
        for link in law_parts.part_links:
            name = parts.part_name(link)
            if name is not None and is_charter_title(name):
                chapters.append(Law(kind=LawKind.CHARTER, url=link.url, name=name, source_url=law_parts.law.url))
    return CharterChapters(found=chapters)
