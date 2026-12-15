import pytest

from runners.pipeline02_organizations_collector.find_rules import (
    CUT,
    MAX_RESULT_CHARS,
    MAX_SEARCH_HITS,
    MAX_TOOL_CALLS,
    Action,
    FindRulesAction,
    Turn,
    chosen_passages,
    chosen_text,
    law_index,
    law_parts,
    run_tool,
    transcript,
)
from runners.pipeline02_organizations_collector.sections import GoverningLawPage
from shared.schemas import LawKind

pytestmark = pytest.mark.unit

_CHARTER = GoverningLawPage(
    id="charter",
    source_url="https://example.org/charter.pdf",
    kind=LawKind.CHARTER,
    text="Section 1. Council\nThe council shall consist of five members elected at large.\nSection 2. Mayor\nThe council shall choose a mayor from its members.\n",
    form_of_government=None,
)
_UNMARKED = GoverningLawPage(
    id="ch-47",
    source_url="https://gc.nh.gov/rsa/html/III/47/47-mrg.htm",
    kind=LawKind.STATUTE,
    text="Section 47:1 Powers\nThe city councils shall have the powers of towns.\n",
    form_of_government=False,
)
_MARKED = GoverningLawPage(
    id="ch-41",
    source_url="https://gc.nh.gov/rsa/html/III/41/41-mrg.htm",
    kind=LawKind.STATUTE,
    text="Section 41:8 Election and Duties\nEvery town, at the annual meeting, shall choose, by ballot, one selectman.\n",
    form_of_government=True,
)


def _search(words: str) -> FindRulesAction:
    return FindRulesAction(action=Action.SEARCH, ids=[], words=words)


def _on(action: Action, *ids: str) -> FindRulesAction:
    return FindRulesAction(action=action, ids=list(ids), words="")


def test_the_places_own_law_comes_first_and_a_statutes_marked_parts_before_the_rest():
    parts = law_parts([_UNMARKED, _MARKED, _CHARTER])

    assert [(part.id, part.page.id) for part in parts] == [("P01", "charter"), ("P02", "ch-41"), ("P03", "ch-47")]


def test_section_ids_run_across_every_part():
    parts = law_parts([_CHARTER, _MARKED])

    assert [section.id for part in parts for section in part.sections] == ["S0001", "S0002", "S0003"]


def test_the_index_shows_the_mark_and_each_parts_size():
    index = law_index(law_parts([_CHARTER, _MARKED]))

    assert "P02 Statutes (form of government): https://gc.nh.gov/rsa/html/III/41/41-mrg.htm, 1 sections" in index
    assert "form of government" not in index.splitlines()[0]


def test_headings_lists_a_parts_sections_with_their_ids():
    result = run_tool(_on(Action.HEADINGS, "P01"), law_parts([_CHARTER]))

    assert result == "P01:\n  S0001: Section 1. Council\n  S0002: Section 2. Mayor"


def test_search_finds_a_phrase_whatever_its_case_and_line_breaks():
    result = run_tool(_search("SHALL CHOOSE,  by ballot"), law_parts([_CHARTER, _MARKED]))

    assert result.startswith("S0003 (P02, Section 41:8 Election and Duties): ")
    assert "one selectman" in result


def test_search_snips_around_the_phrase_not_an_earlier_use_of_its_first_word():
    page = _CHARTER.model_copy(update={"text": "Section 1. Terms\nEvery officer shall serve. " + "Filler text. " * 20 + "Every town shall choose a moderator.\n"})

    result = run_tool(_search("every town shall choose"), law_parts([page]))

    assert "Every town shall choose a moderator." in result


def test_search_with_no_phrase_match_finds_sections_holding_every_word():
    result = run_tool(_search("mayor members"), law_parts([_CHARTER]))

    assert result.startswith("S0002 ")


def test_search_that_finds_nothing_says_so():
    assert run_tool(_search("water department"), law_parts([_CHARTER])) == "No section holds 'water department'."


def test_search_shows_at_most_its_cap_and_says_how_many_more():
    many = _CHARTER.model_copy(update={"text": "".join(f"Section {n}. Officer\nThe clerk.\n" for n in range(MAX_SEARCH_HITS + 5))})

    result = run_tool(_search("clerk"), law_parts([many]))

    assert len(result.splitlines()) == MAX_SEARCH_HITS + 1
    assert result.endswith("5 more: search for more words to narrow it.")


def test_read_gives_a_section_or_a_whole_part():
    parts = law_parts([_CHARTER])

    assert run_tool(_on(Action.READ, "S0002"), parts) == "S0002:\nSection 2. Mayor\nThe council shall choose a mayor from its members.\n"
    assert run_tool(_on(Action.READ, "P01"), parts) == f"P01:\n{_CHARTER.text}"


def test_read_gives_each_named_id_under_its_own_name():
    result = run_tool(_on(Action.READ, "S0001", "S0002"), law_parts([_CHARTER]))

    assert result.startswith("S0001:\nSection 1. Council")
    assert "\n\nS0002:\nSection 2. Mayor" in result


def test_headings_or_read_naming_no_id_asks_for_one():
    assert run_tool(_on(Action.READ), law_parts([_CHARTER])) == "Name at least one id."


def test_a_long_read_is_cut_and_says_so():
    long = _CHARTER.model_copy(update={"text": "x" * (MAX_RESULT_CHARS + 10)})

    result = run_tool(_on(Action.READ, "P01"), law_parts([long]))

    assert result == "P01:\n" + "x" * MAX_RESULT_CHARS + CUT


def test_an_unknown_id_is_answered_with_what_ids_look_like():
    assert run_tool(_on(Action.READ, "S9999"), law_parts([_CHARTER])) == "S9999:\nNo part or section 'S9999': ids look like P03 and S0017."


def test_named_ids_come_back_in_the_laws_order_without_made_up_ones():
    parts = law_parts([_CHARTER, _MARKED])

    chosen = chosen_passages(parts, ["S0003", "S0002", "S7777"])

    assert [(part.id, text) for part, text in chosen] == [
        ("P01", "Section 2. Mayor\nThe council shall choose a mayor from its members.\n"),
        ("P02", _MARKED.text),
    ]


def test_a_named_part_is_its_whole_text():
    [(part, text)] = chosen_passages(law_parts([_CHARTER]), ["P01"])

    assert text == _CHARTER.text


def test_the_chosen_text_puts_each_kind_of_law_under_its_title_once():
    parts = law_parts([_CHARTER, _MARKED, _UNMARKED])

    text = chosen_text(chosen_passages(parts, ["P01", "P02", "P03"]))

    assert text == f"# Charter\n\n{_CHARTER.text}\n\n# Statutes\n\n{_MARKED.text}\n\n{_UNMARKED.text}"


def test_the_transcript_carries_every_action_and_the_actions_left():
    turn = Turn(action=_search("mayor"), result="S0002 (P01, Section 2. Mayor): ...")

    text = transcript("P01 Charter", "The place is X.", [turn])

    assert "Action 1: search mayor\nS0002 (P01, Section 2. Mayor): ..." in text
    assert text.endswith(f"{MAX_TOOL_CALLS - 1} actions left. Your next action:")
