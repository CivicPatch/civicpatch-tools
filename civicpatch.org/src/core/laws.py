"""What saving laws changes: each save sets its place's law of that kind, adding it or replacing the one there."""

from pydantic import BaseModel

from schemas.laws import LawSave
from shared.schemas import Law, LawKind, SavedLaw


class SavedTwice(ValueError):
    """One call names a place's kind twice: which link is meant is the caller's to settle."""


class SavePlan(BaseModel, frozen=True):
    added: list[LawSave]
    changed: list[tuple[SavedLaw, Law]]
    unchanged: list[SavedLaw]


def save_plan(saves: list[LawSave], existing: list[SavedLaw]) -> SavePlan:
    """`existing`: the laws, not parts, of the places `saves` name."""
    _refuse_twice(saves)
    by_place_kind: dict[tuple[str, LawKind], SavedLaw] = {}
    for row in existing:
        by_place_kind[(row.jurisdiction_ocdid, row.kind)] = row
    added: list[LawSave] = []
    changed: list[tuple[SavedLaw, Law]] = []
    unchanged: list[SavedLaw] = []
    for save in saves:
        wanted = Law.model_validate(save.model_dump(include=set(Law.model_fields)))
        row = by_place_kind.get((save.jurisdiction_ocdid, save.kind))
        if row is None:
            added.append(save)
        elif row.law() == wanted:
            unchanged.append(row)
        else:
            changed.append((row, wanted))
    return SavePlan(added=added, changed=changed, unchanged=unchanged)


def _refuse_twice(saves: list[LawSave]) -> None:
    seen: set[tuple[str, LawKind]] = set()
    for save in saves:
        key = (save.jurisdiction_ocdid, save.kind)
        if key in seen:
            raise SavedTwice(f"Not saved: {save.jurisdiction_ocdid} has two {save.kind.value} laws in one call; send one.")
        seen.add(key)
