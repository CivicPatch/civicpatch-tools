"""The form question: only the forms the place's name allows, and only the tests between them, since a test
naming another form drew answers of that form."""

import pytest

from services.open_router.governing_law_prompts import governing_form_question
from shared.schemas import GovernmentForm, JurisdictionLevel

pytestmark = pytest.mark.unit

_TOWN = [GovernmentForm.OPEN_TOWN_MEETING, GovernmentForm.REPRESENTATIVE_TOWN_MEETING]
_CITY = [GovernmentForm.MAYOR_COUNCIL, GovernmentForm.COUNCIL_MANAGER]


def test_a_town_is_told_no_other_form():
    question = governing_form_question(_TOWN, JurisdictionLevel.LOCAL)

    assert "township_board" not in question
    assert "mayor_council" not in question


def test_a_city_gets_the_mayor_test_and_no_town_or_township_form():
    question = governing_form_question(_CITY, JurisdictionLevel.LOCAL)

    assert "does the chief executive sit and vote" in question
    assert "township_board" not in question
    assert "town_meeting" not in question


def test_a_county_offered_a_county_court_is_told_what_sets_it_apart():
    question = governing_form_question([GovernmentForm.COMMISSION, GovernmentForm.COUNTY_COURT], JurisdictionLevel.COUNTIES)

    assert "elected county judge who presides and votes is county_court" in question


def test_the_quote_is_asked_for_as_one_passage():
    assert "continuous passage" in governing_form_question(_CITY, JurisdictionLevel.LOCAL)
