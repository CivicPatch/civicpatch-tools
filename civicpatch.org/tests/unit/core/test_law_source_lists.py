"""A list's entries placed on a state's jurisdictions only when sure, and what saving it changes: its own rows
only, never another list's or a person's."""

import pytest

from core.law_source_lists import placed, refusal_message, save_plan
from schemas.law_source_lists import EntryProblemKind, LawSourceList, ListEntry
from schemas.law_sources import SavedLawSource
from shared.schemas import LawSourceKind
from shared.utils.list_matching import Jurisdiction

pytestmark = pytest.mark.unit

ALAMEDA = Jurisdiction(id="ocd-jurisdiction/country:us/state:ca/place:alameda/government", name="Alameda city")
ALAMEDA_COUNTY = Jurisdiction(id="ocd-jurisdiction/country:us/state:ca/county:alameda/government", name="Alameda County")
FRESNO = Jurisdiction(id="ocd-jurisdiction/country:us/state:ca/place:fresno/government", name="Fresno city")
STATE = [ALAMEDA, ALAMEDA_COUNTY, FRESNO]
LIST_URL = "https://library.municode.com/ca"
CODES = LawSourceList(
    state="ca", kind=LawSourceKind.CODE, listed_by="Municode", listed_by_url=LIST_URL, entries=[ListEntry(name="Fresno")]
)
FRESNO_URL = "https://library.municode.com/ca/fresno"


def _row(ocdid: str, url: str | None, listed_by_url: str | None = LIST_URL, row_id: str = "row-1") -> SavedLawSource:
    listed = {"listed_by": "Municode", "listed_by_url": listed_by_url} if listed_by_url else {"added_by_user_id": "user-1"}
    return SavedLawSource(id=row_id, jurisdiction_ocdid=ocdid, kind=LawSourceKind.CODE, url=url, **listed)


def test_a_name_one_jurisdiction_has_is_placed_there():
    result = placed([ListEntry(name="City of Alameda"), ListEntry(name="Alameda County")], STATE)

    assert set(result.entries) == {ALAMEDA.id, ALAMEDA_COUNTY.id}
    assert result.problems == []


def test_a_name_no_jurisdiction_has_or_several_have_is_a_problem():
    result = placed([ListEntry(name="Dunes City"), ListEntry(name="Alameda")], STATE)

    assert [(problem.entry.name, problem.problem) for problem in result.problems] == [
        ("Dunes City", EntryProblemKind.NO_MATCH),
        ("Alameda", EntryProblemKind.SEVERAL_MATCHES),
    ]
    assert result.problems[1].jurisdiction_ocdids == [ALAMEDA.id, ALAMEDA_COUNTY.id]


def test_an_ocdid_places_an_entry_without_its_name_and_must_be_the_states():
    known = ListEntry(name="Anything", jurisdiction_ocdid=FRESNO.id)
    unknown = ListEntry(name="Fresno", jurisdiction_ocdid="ocd-jurisdiction/country:us/state:or/place:fresno/government")

    result = placed([known, unknown], STATE)

    assert result.entries == {FRESNO.id: known}
    assert [problem.problem for problem in result.problems] == [EntryProblemKind.UNKNOWN_JURISDICTION]


def test_two_entries_on_one_place_are_both_problems():
    result = placed([ListEntry(name="Fresno"), ListEntry(name="City of Fresno")], STATE)

    assert [problem.problem for problem in result.problems] == [EntryProblemKind.LISTED_TWICE] * 2


def test_the_refusal_names_each_entry_and_its_candidates():
    problems = placed([ListEntry(name="Dunes City")], STATE).problems

    message = refusal_message("ca", problems)

    assert message.startswith("Not saved: 1 entries have no single jurisdiction in ca.")
    assert "Dunes City: no_match" in message


def test_a_new_place_is_added():
    plan = save_plan(CODES, {FRESNO.id: ListEntry(name="Fresno", url=FRESNO_URL)}, [])

    assert [(ocdid, law_source.url, law_source.listed_by_url) for ocdid, law_source in plan.added] == [(FRESNO.id, FRESNO_URL, LIST_URL)]


def test_the_lists_own_row_is_left_alone_if_the_same_and_changed_if_not():
    same = save_plan(CODES, {FRESNO.id: ListEntry(name="Fresno", url=FRESNO_URL)}, [_row(FRESNO.id, FRESNO_URL)])
    moved = save_plan(CODES, {FRESNO.id: ListEntry(name="Fresno", url="https://library.municode.com/ca/fresno2")}, [_row(FRESNO.id, FRESNO_URL)])

    assert (len(same.unchanged), same.added, same.changed) == (1, [], [])
    assert [(before.url, after.url) for before, after in moved.changed] == [(FRESNO_URL, "https://library.municode.com/ca/fresno2")]


def test_a_link_another_row_of_the_place_has_adds_nothing():
    persons = _row(FRESNO.id, FRESNO_URL, listed_by_url=None, row_id="hand")

    plan = save_plan(CODES, {FRESNO.id: ListEntry(name="Fresno", url=FRESNO_URL)}, [persons])

    assert (plan.added, plan.already_present) == ([], [persons])


def test_a_persons_other_row_of_the_place_is_not_the_lists():
    persons = _row(FRESNO.id, "https://fresno.example/code", listed_by_url=None, row_id="hand")

    plan = save_plan(CODES, {FRESNO.id: ListEntry(name="Fresno", url=FRESNO_URL)}, [persons])

    assert len(plan.added) == 1
    assert (plan.changed, plan.no_longer_listed) == ([], [])


def test_a_place_the_list_no_longer_names_is_reported_and_kept():
    gone = _row(ALAMEDA.id, "https://library.municode.com/ca/alameda")

    plan = save_plan(CODES, {FRESNO.id: ListEntry(name="Fresno", url=FRESNO_URL)}, [gone])

    assert plan.no_longer_listed == [gone]
