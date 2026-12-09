"""What saving laws changes: each save adds its place's kind, replaces the law there, or leaves an equal one;
a place's kind twice in one call is refused."""

import pytest

from core.laws import SavedTwice, save_plan
from schemas.laws import LawSave
from shared.schemas import LawKind, SavedLaw

pytestmark = pytest.mark.unit

FRESNO = "ocd-jurisdiction/country:us/state:ca/place:fresno/government"
ALAMEDA = "ocd-jurisdiction/country:us/state:ca/place:alameda/government"
FRESNO_CODE = "https://library.municode.com/ca/fresno"


def _saved(ocdid: str, kind: LawKind, url: str, **fields) -> SavedLaw:
    return SavedLaw(id=f"{ocdid}-{kind.value}", jurisdiction_ocdid=ocdid, kind=kind, url=url, added_by_user_id="user-1", **fields)


def test_a_kind_the_place_lacks_is_added():
    save = LawSave(jurisdiction_ocdid=FRESNO, kind=LawKind.CODE, url=FRESNO_CODE)

    plan = save_plan([save], [_saved(FRESNO, LawKind.CHARTER, "https://fresno.gov/charter")])

    assert (plan.added, plan.changed, plan.unchanged) == ([save], [], [])


def test_a_kind_the_place_has_is_replaced_with_every_field_the_save_states():
    there = _saved(FRESNO, LawKind.CODE, FRESNO_CODE, name="Fresno Municipal Code")
    save = LawSave(jurisdiction_ocdid=FRESNO, kind=LawKind.CODE, url=f"{FRESNO_CODE}/v2", citation="FMC")

    plan = save_plan([save], [there])

    [(before, after)] = plan.changed
    assert before == there
    assert (after.url, after.name, after.citation) == (f"{FRESNO_CODE}/v2", None, "FMC")


def test_a_save_equal_to_the_law_there_changes_nothing():
    there = _saved(FRESNO, LawKind.CODE, FRESNO_CODE)

    plan = save_plan([LawSave(jurisdiction_ocdid=FRESNO, kind=LawKind.CODE, url=FRESNO_CODE)], [there])

    assert (plan.added, plan.changed, plan.unchanged) == ([], [], [there])


def test_the_same_kind_at_another_place_is_that_places_own():
    save = LawSave(jurisdiction_ocdid=ALAMEDA, kind=LawKind.CODE, url="https://library.municode.com/ca/alameda")

    plan = save_plan([save], [_saved(FRESNO, LawKind.CODE, FRESNO_CODE)])

    assert plan.added == [save]


def test_a_places_kind_twice_in_one_call_is_refused():
    first = LawSave(jurisdiction_ocdid=FRESNO, kind=LawKind.CODE, url=FRESNO_CODE)
    second = LawSave(jurisdiction_ocdid=FRESNO, kind=LawKind.CODE, url=f"{FRESNO_CODE}/v2")

    with pytest.raises(SavedTwice, match="two code laws"):
        save_plan([first, second], [])
