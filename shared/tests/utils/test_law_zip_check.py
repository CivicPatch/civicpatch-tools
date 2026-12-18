import json

from shared.utils.file_limits import MAX_PARTS
from shared.utils.law_zip import QUOTE_ON_FALSE, UNQUOTED_MARK
from shared.utils.law_zip_check import (
    NONE_MARKED,
    ManifestOk,
    ManifestProblems,
    MarkedChapter,
    TitleCount,
    check_manifest,
)

_TOWNS = "Title III: Towns, Cities, Village Districts"
_COUNTIES = "Title II: Counties"


def _quote(chapter: str) -> str:
    return f"The officers of chapter {chapter} shall be chosen by ballot."


def _entry(chapter: str, title: str = _TOWNS, mark: bool = True, host: str = "gc.nh.gov") -> dict:
    folder = title.split(":")[0].replace(" ", "")
    quoted = {"form_of_government_quote": _quote(chapter)} if mark else {}
    return {
        **quoted,
        "paths": [f"{folder}/{chapter}/{chapter}-mrg.htm"],
        "source_url": f"https://{host}/rsa/html/{folder}/{chapter}/{chapter}-mrg.htm",
        "title": title,
        "chapter": chapter,
        "heading": f"Chapter {chapter}",
        "form_of_government": mark,
    }


def _check(*entries: dict) -> ManifestOk | ManifestProblems:
    return check_manifest(json.dumps({"entries": list(entries)}))


def _problems(*entries: dict) -> tuple[str, ...]:
    answer = _check(*entries)
    assert isinstance(answer, ManifestProblems)
    return answer.problems


def test_a_good_manifest_answers_its_chapters_marks_and_titles_in_order():
    answer = _check(_entry("28", title=_COUNTIES), _entry("41"), _entry("42", mark=False))

    assert answer == ManifestOk(
        chapters=3,
        marked=2,
        titles=(TitleCount(title=_COUNTIES, chapters=1), TitleCount(title=_TOWNS, chapters=2)),
        marked_chapters=(
            MarkedChapter(title=_COUNTIES, chapter="28", quote=_quote("28")),
            MarkedChapter(title=_TOWNS, chapter="41", quote=_quote("41")),
        ),
    )


def test_text_that_is_not_json_is_a_problem():
    answer = check_manifest("{entries: ")

    assert isinstance(answer, ManifestProblems)
    assert "Invalid JSON" in answer.problems[0]


def test_json_nested_past_the_parsers_depth_is_a_problem():
    depth = 100_000
    answer = check_manifest('{"entries":' + "[" * depth + "]" * depth + "}")

    assert isinstance(answer, ManifestProblems)


def test_every_entry_missing_its_mark_is_named():
    unmarked = [_entry("40"), _entry("41")]
    for entry in unmarked:
        del entry["form_of_government"]

    assert _problems(*unmarked) == (
        "entries.0.form_of_government: Field required",
        "entries.1.form_of_government: Field required",
    )


def test_an_empty_list_is_named_beside_another_problem():
    answer = check_manifest(json.dumps({"entries": [], "notes": "x"}))

    assert isinstance(answer, ManifestProblems)
    assert len(answer.problems) == 2
    assert answer.problems[0].startswith("entries: Tuple should have at least 1 item")


def test_a_manifest_with_no_chapter_marked_true_is_a_problem():
    assert _problems(_entry("40", mark=False), _entry("41", mark=False)) == (NONE_MARKED,)


def test_a_true_mark_without_its_quote_is_a_problem():
    unquoted = _entry("41")
    del unquoted["form_of_government_quote"]

    assert _problems(_entry("40"), unquoted) == (f"{_TOWNS}, chapter 41: {UNQUOTED_MARK}",)


def test_a_quote_on_a_false_mark_is_a_problem():
    quoted = _entry("41", mark=False)
    quoted["form_of_government_quote"] = _quote("41")

    assert _problems(_entry("40"), quoted) == (f"{_TOWNS}, chapter 41: {QUOTE_ON_FALSE}",)


def test_an_empty_quote_is_a_problem():
    empty = _entry("41")
    empty["form_of_government_quote"] = ""

    assert _problems(empty)[0].startswith("entries.0.form_of_government_quote: String should have at least 1 character")


def test_a_source_url_on_another_host_is_a_problem():
    problems = _problems(_entry("40"), _entry("41", host="statutes.example.gov"))

    assert len(problems) == 1
    assert "another host" in problems[0]


def test_a_chapter_listed_twice_in_one_title_is_a_problem_and_in_two_titles_is_not():
    twice = _entry("41")
    twice["source_url"] = "https://gc.nh.gov/rsa/html/TitleIII/41/41-again.htm"
    twice["paths"] = ["TitleIII/41/41-again.htm"]

    assert _problems(_entry("41"), twice) == (f"{_TOWNS}, chapter 41 is listed twice",)
    assert isinstance(_check(_entry("1", title=_COUNTIES), _entry("1")), ManifestOk)


def test_a_source_url_listed_twice_is_a_problem():
    again = _entry("41")
    again["chapter"] = "41-A"
    again["paths"] = ["TitleIII/41-A/41-A.htm"]

    assert _problems(_entry("41"), again) == ("https://gc.nh.gov/rsa/html/TitleIII/41/41-mrg.htm is listed twice",)


def test_listing_and_marking_problems_come_back_together():
    problems = _problems(_entry("40", mark=False), _entry("41", mark=False, host="statutes.example.gov"))

    assert len(problems) == 2
    assert NONE_MARKED in problems


def test_a_failing_entry_does_not_hide_the_other_entries_problems():
    unmarked = _entry("40")
    del unmarked["form_of_government"]

    problems = _problems(unmarked, _entry("41", mark=False), _entry("42", mark=False, host="statutes.example.gov"))

    assert problems[0] == "entries.0.form_of_government: Field required"
    assert any("another host" in problem for problem in problems)
    assert NONE_MARKED not in problems


def test_the_manifests_own_rules_still_apply():
    unsafe = _entry("41")
    unsafe["paths"] = ["../41.htm"]

    assert any("climbs out of the zip" in problem for problem in _problems(unsafe))
    assert _problems() == ("entries: Tuple should have at least 1 item after validation, not 0",)
    assert any(str(MAX_PARTS) in problem for problem in _problems(*[_entry(str(n)) for n in range(MAX_PARTS + 1)]))
