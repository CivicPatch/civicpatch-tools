import pytest

from services.open_router.governing_law_prompts import governing_role_question

pytestmark = pytest.mark.unit


def test_the_question_lists_the_roles_other_names():
    question = governing_role_question("Council Member", "Council", ["Council Member", "alderman", "aldermen"])

    assert 'The law may write it as any of: "alderman", "aldermen".' in question


def test_a_role_with_no_other_name_lists_none():
    question = governing_role_question("Mayor", "Office of the Mayor", ["Mayor"])

    assert "may write it as" not in question
