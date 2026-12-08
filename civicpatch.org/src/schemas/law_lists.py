from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from schemas.laws import SavedLaw
from shared.schemas import JurisdictionLevel, LawKind

MAX_LIST_ENTRIES = 5000


class ListEntry(BaseModel, frozen=True):
    """One place a list names. `name` is the place's own, as the list words it ("City of Alameda");
    `jurisdiction_ocdid` places it without matching the name."""

    name: str = Field(min_length=1)
    url: str | None = Field(default=None, min_length=1)
    jurisdiction_ocdid: str | None = None


class LawList(BaseModel):
    """`POST /api/v1/law_lists`: one list, every place it names. Its rows are found again by `listed_by_url`."""

    state: str = Field(pattern=r"^[a-z]{2}$")
    kind: LawKind
    listed_by: str = Field(min_length=1)
    listed_by_url: str = Field(min_length=1)
    as_of: date | None = None
    # The one level the list covers, so a name is matched there only (a charter-cities list: "Fresno" is the
    # city, never the county); None matches both, as a code directory needs.
    level: Literal[JurisdictionLevel.LOCAL, JurisdictionLevel.COUNTIES] | None = None
    entries: list[ListEntry] = Field(min_length=1, max_length=MAX_LIST_ENTRIES)


class SavedListSummary(BaseModel):
    """One list saved for a state: what a recheck fetches again, and a restart skips."""

    listed_by: str
    listed_by_url: str
    kind: LawKind
    as_of: date | None
    row_count: int


class EntryProblemKind(StrEnum):
    NO_MATCH = "no_match"
    SEVERAL_MATCHES = "several_matches"
    UNKNOWN_JURISDICTION = "unknown_jurisdiction"
    LISTED_TWICE = "listed_twice"


class EntryProblem(BaseModel, frozen=True):
    entry: ListEntry
    problem: EntryProblemKind
    jurisdiction_ocdids: list[str] = Field(default_factory=list)


class ListRefusedDetail(BaseModel):
    """A 422's detail: nothing was saved."""

    message: str
    problems: list[EntryProblem]


class ChangedLaw(BaseModel):
    before: SavedLaw
    after: SavedLaw


class SavedList(BaseModel):
    added: list[SavedLaw]
    changed: list[ChangedLaw]
    unchanged_count: int
    # Another row of the place already has the entry's link: a person's or another list's.
    already_present: list[SavedLaw]
    # The list named these places before and doesn't now; their rows are kept.
    no_longer_listed: list[SavedLaw]
