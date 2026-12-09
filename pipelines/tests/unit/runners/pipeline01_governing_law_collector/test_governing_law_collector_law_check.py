from unittest.mock import AsyncMock, patch

import pytest
from runners.pipeline01_governing_law_collector import law_check
from services.open_router.decisions import ChoiceAnswer
from shared.schemas import LawKind

pytestmark = pytest.mark.unit

CHOOSE = "runners.pipeline01_governing_law_collector.law_check.decisions.choose"
_CHARTER_TEXT = "# Charter of the Town of Stowe\n\n## Article 1\n\n" + "§ 1. Corporate existence retained. " * 40


async def _checked(kind: LawKind, markdown: str, answer: ChoiceAnswer) -> tuple[bool, AsyncMock]:
    choose = AsyncMock(return_value=answer)
    with patch(CHOOSE, new=choose):
        kept = await law_check.is_the_law(kind, markdown, "https://stowe.gov/charter", "Stowe town", "run-1", "ocd")
    return kept, choose


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind,choice,kept",
    [
        (LawKind.CHARTER, "charter", True),
        (LawKind.CHARTER, "amendment", True),
        (LawKind.CHARTER, "proposed", False),
        (LawKind.STATUTE, "charter", False),
        (LawKind.CODE, "code", True),
    ],
)
async def test_a_page_is_kept_only_as_a_label_of_its_kind(kind: LawKind, choice: str, kept: bool):
    assert (await _checked(kind, _CHARTER_TEXT, ChoiceAnswer(choice=choice, confidence=0.9)))[0] is kept


@pytest.mark.asyncio
async def test_an_unsure_answer_is_not_kept():
    assert not (await _checked(LawKind.CHARTER, _CHARTER_TEXT, ChoiceAnswer(choice="charter", confidence=0.4)))[0]


@pytest.mark.asyncio
async def test_a_short_page_or_one_without_a_law_word_is_refused_without_asking():
    short, choose = await _checked(LawKind.CHARTER, "# Charter", ChoiceAnswer(choice="charter", confidence=0.9))
    wordless, _ = await _checked(LawKind.CHARTER, "Welcome to Stowe. " * 100, ChoiceAnswer(choice="charter", confidence=0.9))

    assert (short, wordless) == (False, False)
    choose.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [LawKind.OPTIONAL_PLAN, LawKind.BALLOT_MEASURE])
async def test_a_plan_or_ballot_measure_is_taken_as_saved(kind: LawKind):
    kept, choose = await _checked(kind, "short", ChoiceAnswer())

    assert kept
    choose.assert_not_awaited()


def test_the_model_is_shown_the_opening_and_the_headings():
    state = law_check.document_state(_CHARTER_TEXT, "https://stowe.gov/charter", "Stowe town")

    assert state["headings"][:2] == ["# Charter of the Town of Stowe", "## Article 1"]
    assert state["opening"] == _CHARTER_TEXT[: law_check.OPENING_CHARS]
