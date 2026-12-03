"""Publishers' directory entries matched to a state's jurisdictions by pipeline 1's own charter title
matcher, and the charter links file they are written into."""

from collections import defaultdict

from pydantic import BaseModel

from .finders.state_index import charter_title_matches

JURISDICTIONS_BLOCK = "jurisdictions:"


class DirectoryEntry(BaseModel, frozen=True):
    name: str
    url: str
    titles: tuple[str, ...]


class Jurisdiction(BaseModel, frozen=True):
    id: str
    name: str


class Ambiguous(BaseModel, frozen=True):
    entry: DirectoryEntry
    jurisdiction_ids: tuple[str, ...]


class ListedTwice(BaseModel, frozen=True):
    jurisdiction_id: str
    urls: tuple[str, ...]


class Matches(BaseModel, frozen=True):
    listed: dict[str, str]
    unmatched: tuple[DirectoryEntry, ...]
    ambiguous: tuple[Ambiguous, ...]
    listed_twice: tuple[ListedTwice, ...]


def _candidates(entry: DirectoryEntry, jurisdictions: list[Jurisdiction]) -> list[str]:
    return [
        jurisdiction.id
        for jurisdiction in jurisdictions
        if any(charter_title_matches(title, jurisdiction.name, entry.name) for title in entry.titles)
    ]


def matched(entries: list[DirectoryEntry], jurisdictions: list[Jurisdiction]) -> Matches:
    """Each entry that names exactly one jurisdiction lists it there. An entry naming none or several,
    and a jurisdiction two entries name, are left out for a person to decide."""
    urls_by_jurisdiction: dict[str, list[str]] = defaultdict(list)
    unmatched: list[DirectoryEntry] = []
    ambiguous: list[Ambiguous] = []
    for entry in entries:
        candidates = _candidates(entry, jurisdictions)
        if not candidates:
            unmatched.append(entry)
        elif len(candidates) > 1:
            ambiguous.append(Ambiguous(entry=entry, jurisdiction_ids=tuple(candidates)))
        else:
            urls_by_jurisdiction[candidates[0]].append(entry.url)
    listed = {jurisdiction_id: urls[0] for jurisdiction_id, urls in urls_by_jurisdiction.items() if len(urls) == 1}
    listed_twice = [
        ListedTwice(jurisdiction_id=jurisdiction_id, urls=tuple(urls)) for jurisdiction_id, urls in urls_by_jurisdiction.items() if len(urls) > 1
    ]
    return Matches(listed=listed, unmatched=tuple(unmatched), ambiguous=tuple(ambiguous), listed_twice=tuple(listed_twice))


def with_jurisdictions(file_text: str, listed: dict[str, str]) -> str:
    """The file with its `jurisdictions:` block, always last, replaced; anything above it is kept."""
    kept = file_text.split(JURISDICTIONS_BLOCK, 1)[0].rstrip()
    lines = [f"  {jurisdiction_id}: {listed[jurisdiction_id]}" for jurisdiction_id in sorted(listed)]
    block = "\n".join([JURISDICTIONS_BLOCK, *lines]) if lines else ""
    return "\n\n".join(part for part in (kept, block) if part) + "\n"
