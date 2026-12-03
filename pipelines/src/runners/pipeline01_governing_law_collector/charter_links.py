"""Where a state publishes its jurisdictions' charters: one file per state and level, kept with the
pipeline that reads it rather than in open-data's config."""

from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator

from shared.utils.id_utils import parse_jurisdiction_ocdid

CHARTER_LINKS_DIR = Path(__file__).parent / "charter_links"
CHARTER_LINKS_FILES = "*/*.yml"
PLACE_PLACEHOLDER = "{place}"


class TextLink(BaseModel):
    """How an index link reaches its full text: `old` in the url becomes `new`, once."""

    old: str
    new: str


class CharterLinkList(BaseModel):
    """A web page the state publishes with one link per charter, whose text names the place.
    A list of another shape (a spreadsheet, a search form) is another block, not this one."""

    url: str
    # A charter's whole link text: {lsad} and {place} are the jurisdiction's, {*} is anything.
    # Vermont's "Chapter {*} : {lsad} of {place}" is "Chapter 153 : Town of Stowe" for Stowe town.
    title: str
    text_link: TextLink | None = None

    @model_validator(mode="after")
    def _title_names_the_place(self) -> "CharterLinkList":
        if PLACE_PLACEHOLDER not in self.title:
            raise ValueError(f"charter_link_list title {self.title!r} has no {PLACE_PLACEHOLDER}")
        return self


class CharterLinks(BaseModel):
    charter_link_list: CharterLinkList | None = None
    # Jurisdiction ocdid to the charter's url, exported by hand from a publisher's directory, which
    # refuses automated fetches; the search starts there.
    jurisdictions: dict[str, str] = {}

    @model_validator(mode="after")
    def _keys_are_ocdids(self) -> "CharterLinks":
        for jurisdiction_ocdid in self.jurisdictions:
            parse_jurisdiction_ocdid(jurisdiction_ocdid)
        return self


def parse_charter_links(text: str) -> CharterLinks:
    return CharterLinks.model_validate(yaml.safe_load(text) or {})


def charter_links_path(jurisdiction_ocdid: str) -> Path:
    parsed = parse_jurisdiction_ocdid(jurisdiction_ocdid)
    return CHARTER_LINKS_DIR / parsed.state / f"{parsed.level}.yml"


def read_charter_links(jurisdiction_ocdid: str) -> CharterLinks:
    """A state and level with no file publishes no list."""
    path = charter_links_path(jurisdiction_ocdid)
    if not path.exists():
        return CharterLinks()
    return parse_charter_links(path.read_text())
