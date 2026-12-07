"""A list's entry names matched to a state's jurisdictions, whole text only."""

import pytest

from shared.utils.list_matching import CHARTER_NAME_TITLES, Jurisdiction, charter_title_matches, named

pytestmark = pytest.mark.unit

ALBANY = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/place:albany/government", name="Albany city")
OREGON_CITY = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/place:oregon_city/government", name="Oregon City city")
CLATSOP = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/county:clatsop/government", name="Clatsop County")
_VERMONT_TITLE = "Chapter {*} : {lsad} of {place}"


def test_a_charter_title_matches_the_whole_link_text():
    assert charter_title_matches(_VERMONT_TITLE, "Stowe town", "Chapter  153 :  Town of Stowe")
    assert charter_title_matches(_VERMONT_TITLE, "St. Albans city", "Chapter 011 : City of St. Albans")
    assert charter_title_matches(_VERMONT_TITLE, "Northfield town", "Chapter 129D : Town of Northfield")


def test_a_title_with_anything_more_or_less_does_not_match():
    assert not charter_title_matches(_VERMONT_TITLE, "Essex Junction village", "Chapter 221 : Village of Essex Junction [Repealed]")
    assert not charter_title_matches(_VERMONT_TITLE, "Stowe town", "Visiting the Town of Stowe")
    assert not charter_title_matches(_VERMONT_TITLE, "Barre town", "Chapter 001 : City of Barre")


def test_a_state_that_lists_charters_by_place_alone_needs_no_lsad():
    assert charter_title_matches("{place}", "Dover city", "Dover")


def test_a_name_is_named_by_any_of_the_titles():
    assert named("City of Albany", CHARTER_NAME_TITLES, [ALBANY, OREGON_CITY, CLATSOP]) == [ALBANY.id]
    assert named("Clatsop County", CHARTER_NAME_TITLES, [ALBANY, CLATSOP]) == [CLATSOP.id]
    assert named("Dunes City", CHARTER_NAME_TITLES, [ALBANY, CLATSOP]) == []
