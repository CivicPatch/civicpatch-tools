import pytest

from services.open_router.governing_law_prompts import find_rules_question

pytestmark = pytest.mark.unit


def test_the_question_names_the_place_and_each_office_with_its_organization():
    question = find_rules_question("Gilford town", [("Select Board", "Select Board Member"), ("Town Meeting", "Moderator")])

    assert "The place is Gilford town." in question
    assert "- Select Board Member, of the Select Board\n- Moderator, of the Town Meeting" in question
