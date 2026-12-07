"""A list's entries placed on a state's jurisdictions, and what saving it changes. Only a sure match places an
entry; anything else refuses the whole list, for the caller to settle."""

from collections import defaultdict

from pydantic import BaseModel

from schemas.law_source_lists import EntryProblem, EntryProblemKind, LawSourceList, ListEntry
from schemas.law_sources import SavedLawSource
from shared.schemas import LawSource
from shared.utils.list_matching import CHARTER_NAME_TITLES, Jurisdiction, named

MAX_PROBLEMS_LISTED = 50


class Placed(BaseModel, frozen=True):
    entries: dict[str, ListEntry]
    problems: list[EntryProblem]


class SavePlan(BaseModel, frozen=True):
    added: list[tuple[str, LawSource]]
    changed: list[tuple[SavedLawSource, LawSource]]
    unchanged: list[SavedLawSource]
    already_present: list[SavedLawSource]
    no_longer_listed: list[SavedLawSource]


def placed(entries: list[ListEntry], jurisdictions: list[Jurisdiction]) -> Placed:
    known = {jurisdiction.id for jurisdiction in jurisdictions}
    by_place: dict[str, list[ListEntry]] = defaultdict(list)
    problems: list[EntryProblem] = []
    for entry in entries:
        candidates = _candidates(entry, jurisdictions, known)
        if len(candidates) == 1:
            by_place[candidates[0]].append(entry)
        else:
            problems.append(_unplaced(entry, candidates))
    for ocdid, named_twice in by_place.items():
        if len(named_twice) > 1:
            problems.extend(EntryProblem(entry=entry, problem=EntryProblemKind.LISTED_TWICE, jurisdiction_ocdids=[ocdid]) for entry in named_twice)
    return Placed(entries={ocdid: listed[0] for ocdid, listed in by_place.items()}, problems=problems)


def _candidates(entry: ListEntry, jurisdictions: list[Jurisdiction], known: set[str]) -> list[str]:
    if entry.jurisdiction_ocdid is None:
        return named(entry.name, CHARTER_NAME_TITLES, jurisdictions)
    return [entry.jurisdiction_ocdid] if entry.jurisdiction_ocdid in known else []


def _unplaced(entry: ListEntry, candidates: list[str]) -> EntryProblem:
    if candidates:
        return EntryProblem(entry=entry, problem=EntryProblemKind.SEVERAL_MATCHES, jurisdiction_ocdids=candidates)
    if entry.jurisdiction_ocdid is not None:
        return EntryProblem(entry=entry, problem=EntryProblemKind.UNKNOWN_JURISDICTION)
    return EntryProblem(entry=entry, problem=EntryProblemKind.NO_MATCH)


def refusal_message(state: str, problems: list[EntryProblem]) -> str:
    lines = [_problem_line(problem) for problem in problems[:MAX_PROBLEMS_LISTED]]
    more = len(problems) - MAX_PROBLEMS_LISTED
    return (
        f"Not saved: {len(problems)} entries have no single jurisdiction in {state}. Settle each, by investigating if "
        "needed, set its jurisdiction_ocdid (or leave it out), and send the whole list again. "
        + "; ".join(lines)
        + (f"; and {more} more" if more > 0 else "")
    )


def _problem_line(problem: EntryProblem) -> str:
    ocdids = f" ({', '.join(problem.jurisdiction_ocdids)})" if problem.jurisdiction_ocdids else ""
    return f"{problem.entry.name}: {problem.problem.value}{ocdids}"


def save_plan(law_source_list: LawSourceList, entries: dict[str, ListEntry], existing: list[SavedLawSource]) -> SavePlan:
    """`existing`: every row of the entries' places, and every row of this list."""
    ours = {row.jurisdiction_ocdid: row for row in existing if row.listed_by_url == law_source_list.listed_by_url}
    added: list[tuple[str, LawSource]] = []
    changed: list[tuple[SavedLawSource, LawSource]] = []
    unchanged: list[SavedLawSource] = []
    already_present: list[SavedLawSource] = []
    for ocdid, entry in entries.items():
        wanted = _law_source(law_source_list, entry)
        other = _other_with_link(existing, ocdid, wanted)
        row = ours.get(ocdid)
        if other is not None:
            already_present.append(other)
        elif row is None:
            added.append((ocdid, wanted))
        elif row.law_source() == wanted:
            unchanged.append(row)
        else:
            changed.append((row, wanted))
    no_longer_listed = [row for ocdid, row in ours.items() if ocdid not in entries]
    return SavePlan(added=added, changed=changed, unchanged=unchanged, already_present=already_present, no_longer_listed=no_longer_listed)


def _law_source(law_source_list: LawSourceList, entry: ListEntry) -> LawSource:
    return LawSource(
        kind=law_source_list.kind,
        url=entry.url,
        listed_by=law_source_list.listed_by,
        listed_by_url=law_source_list.listed_by_url,
        as_of=law_source_list.as_of,
    )


def _other_with_link(existing: list[SavedLawSource], ocdid: str, wanted: LawSource) -> SavedLawSource | None:
    # The database holds one row per place, kind and url; a link-less row never collides.
    if wanted.url is None:
        return None
    for row in existing:
        if (row.jurisdiction_ocdid, row.kind, row.url) == (ocdid, wanted.kind, wanted.url) and row.listed_by_url != wanted.listed_by_url:
            return row
    return None
