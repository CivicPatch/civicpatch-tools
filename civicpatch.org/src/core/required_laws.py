from collections.abc import Sequence

from schemas.required_laws import RequiredLaw
from shared.schemas import Law, LawKind, LawVersion


def required_kinds(place_name: str, rules: list[RequiredLaw]) -> list[LawKind]:
    words = place_name.lower().split()
    if not words:
        return []
    lsad = words[-1]
    kinds: list[LawKind] = []
    for rule in rules:
        if rule.lsad.lower() == lsad and rule.kind not in kinds:
            kinds.append(rule.kind)
    return kinds


def missing_kinds(laws: Sequence[Law], required: list[LawKind]) -> list[LawKind]:
    present = [law.kind for law in laws]
    return [kind for kind in required if kind not in present]


def has_a_statute(versions: list[LawVersion]) -> bool:
    for version in versions:
        if version.kind == LawKind.STATUTE:
            return True
    return False
