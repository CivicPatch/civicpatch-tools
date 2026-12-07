"""A list's entry names matched to a state's jurisdictions: by title pattern, whole-text matches only."""

import re

from pydantic import BaseModel

from shared.utils.government_forms import name_suffix

PLACE_PLACEHOLDER = "{place}"
# A state's list names a place bare ("Fresno"), with its kind after ("Fresno County") or before ("City of Fresno").
CHARTER_NAME_TITLES = ("{place}", "{place} {lsad}", "{lsad} of {place}")
TITLE_PLACEHOLDERS = ("{lsad}", PLACE_PLACEHOLDER, "{*}")


def charter_title_matches(title: str, name: str, link_text: str) -> bool:
    """Whether an index link's whole text is this jurisdiction's charter title, ignoring case and
    spacing. A title with anything more, "[Repealed]" say, does not match."""
    lsad = name_suffix(name)
    values = {"{lsad}": lsad, PLACE_PLACEHOLDER: name[: -len(lsad)].strip() if lsad else name, "{*}": None}
    pattern = ""
    for part in re.split(r"(\{lsad\}|\{place\}|\{\*\})", _spaced(title)):
        if part in TITLE_PLACEHOLDERS:
            value = values[part]
            pattern += ".+?" if value is None else re.escape(_spaced(value))
        else:
            pattern += re.escape(part)
    return re.fullmatch(pattern, _spaced(link_text), re.IGNORECASE) is not None


def _spaced(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class Jurisdiction(BaseModel, frozen=True):
    id: str
    name: str


def named(name: str, titles: tuple[str, ...], jurisdictions: list[Jurisdiction]) -> list[str]:
    """Every jurisdiction one of the titles turns into exactly this name."""
    return [
        jurisdiction.id
        for jurisdiction in jurisdictions
        if any(charter_title_matches(title, jurisdiction.name, name) for title in titles)
    ]
