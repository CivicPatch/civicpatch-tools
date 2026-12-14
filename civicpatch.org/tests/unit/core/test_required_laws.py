import pytest
from pydantic import ValidationError
from shared.schemas import Law, LawKind

from core.required_laws import missing_kinds, required_kinds
from schemas.required_laws import RequiredLaw

pytestmark = pytest.mark.unit

_CITY_CHARTER = RequiredLaw(state="nh", lsad="city", kind=LawKind.CHARTER, citation="RSA 49-B:2")


@pytest.mark.parametrize(
    ("place_name", "kinds"),
    [("Nashua city", [LawKind.CHARTER]), ("Hudson town", []), ("Lebanon City", [LawKind.CHARTER]), ("Cityview town", [])],
)
def test_a_place_must_have_the_kinds_whose_rule_names_the_last_word_of_its_name(place_name: str, kinds: list[LawKind]):
    assert required_kinds(place_name, [_CITY_CHARTER]) == kinds


def test_two_rules_for_one_kind_name_it_once():
    other_citation = _CITY_CHARTER.model_copy(update={"citation": "RSA 49-C:1"})

    assert required_kinds("Nashua city", [_CITY_CHARTER, other_citation]) == [LawKind.CHARTER]


def test_a_place_with_no_name_stored_must_have_nothing():
    assert required_kinds("", [_CITY_CHARTER]) == []


def test_a_kind_is_missing_until_one_of_the_laws_is_of_it():
    charter = Law(kind=LawKind.CHARTER, url="https://x.gov/charter")
    code = Law(kind=LawKind.CODE, url="https://x.gov/code")

    assert missing_kinds([code], [LawKind.CHARTER]) == [LawKind.CHARTER]
    assert missing_kinds([code, charter], [LawKind.CHARTER]) == []


def test_a_rule_for_a_code_that_is_no_state_is_refused():
    with pytest.raises(ValidationError, match="Not a state's two-letter code"):
        RequiredLaw(state="zz", lsad="city", kind=LawKind.CHARTER, citation="RSA 49-B:2")
