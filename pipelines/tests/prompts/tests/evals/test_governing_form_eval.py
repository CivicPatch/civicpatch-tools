"""Which form of government the law gives a place (plan step 6c), asked as CHOOSE_FORM asks it: the law, then
`governing_form_question` with the forms the place's name allows.

A case is one charter from `governing_role` (its `input.md`) and, for a town, the state's statutes from
`_statutes`, each read as SELECT_SECTIONS reads it under its kind's title; the place's name and level, the
expected form, and each choice's bodies and offices as `form_names` derives them from open-data's config. A case is right when the run would save the expected form: that form answered, with a
quote `form_source` finds naming one of its bodies or offices. Expected `not_settled`: right when nothing
would be saved. Asked once per case, as a run asks.
"""

import os
import pathlib
import time

import pytest
import requests
import yaml

import services.open_router.llm as open_router_llm
import services.open_router.governing_law_prompts as governing_law_prompts
from eval_utils import gather_capped, record_history, record_run, text_as_read, write_pass_fail_report
from runners.pipeline02_organizations_collector.government_form import answered_government_form, form_source
from runners.pipeline02_organizations_collector.schemas import GovernmentFormAnswer
from runners.pipeline02_organizations_collector.sections import LAW_KIND_TITLES, GoverningLawPage
from shared.schemas import GovernmentForm, JurisdictionLevel, LawKind
from utils import cost_utils

pytestmark = [pytest.mark.evals]

EVAL_CASES_DIR = "tests/prompts/datasets/local/governing_form"
LAW_CASES_DIR = "tests/prompts/datasets/local/governing_role"
STATUTES_DIR = "tests/prompts/datasets/local/governing_form/_statutes"
EVALS_DIR = "tests/prompts/tests/evals/governing_form"
MODEL_NAME = "open_router"
CASES_AT_ONCE = 4
_EVAL_RUN_ID = "run-eval"
# The role cases' texts carry the title the role eval sends; a stored version has none, the title is added.
_CHARTER_TITLE = "# Charter\n\n"
NOT_SETTLED = governing_law_prompts.GOVERNMENT_FORM_NOT_SETTLED
# `run_prompt` names its log by jurisdiction; the cases are charters, so one id for all.
_LOG_JURISDICTION = "ocd-jurisdiction/country:us/state:vt/place:eval/government"


def load_cases() -> list[dict]:
    """`EVAL_CASE_PREFIX` keeps only the cases whose folder starts with it (`vt_`): one state at a time."""
    prefix = os.getenv("EVAL_CASE_PREFIX", "")
    cases = []
    for case_dir in sorted(pathlib.Path(EVAL_CASES_DIR).iterdir()):
        expected_path = case_dir / "expected.yml"
        if not expected_path.exists() or not case_dir.name.startswith(prefix):
            continue
        expected = yaml.safe_load(expected_path.read_text())
        charter = (pathlib.Path(LAW_CASES_DIR) / expected["law_case"] / "input.md").read_text().removeprefix(_CHARTER_TITLE)
        pages = [GoverningLawPage(id=case_dir.name, source_url=expected["source_url"], kind=LawKind.CHARTER, text=charter)]
        for statute in expected.get("statutes", []):
            text = (pathlib.Path(STATUTES_DIR) / statute["file"]).read_text()
            pages.append(GoverningLawPage(id=statute["file"], source_url=statute["source_url"], kind=LawKind.STATUTE, text=text))
        cases.append({"id": case_dir.name, "case_path": str(case_dir), "expected": expected, "pages": pages, "law": law_as_read(pages)})
    return cases


def law_as_read(pages: list[GoverningLawPage]) -> str:
    """Each law under its kind's title, charter first, as SELECT_SECTIONS joins them."""
    return "\n\n".join(f"{LAW_KIND_TITLES[page.kind]}\n\n{text_as_read(page.text, page.source_url, page.kind)}" for page in pages)


_eval_cases = load_cases()


def saved_form(case: dict, answer: GovernmentFormAnswer) -> str:
    """What a run would save: the form, or `not_settled` when it would save none."""
    choices = [GovernmentForm(choice) for choice in case["expected"]["choices"]]
    government_form = answered_government_form(answer, choices)
    if government_form is None:
        return NOT_SETTLED
    if form_source(answer.quote, case["pages"], case["expected"]["choices"][government_form.value]) is None:
        return NOT_SETTLED
    return government_form.value


async def ask(case: dict) -> GovernmentFormAnswer | None:
    """None when the call still failed after `run_prompt`'s retries (a bad body is a ValueError), scored wrong."""
    expected = case["expected"]
    choices = [GovernmentForm(choice) for choice in expected["choices"]]
    question = governing_law_prompts.governing_form_question(choices, JurisdictionLevel(expected["level"]))
    try:
        response = await open_router_llm.run_prompt(
            _EVAL_RUN_ID,
            _LOG_JURISDICTION,
            governing_law_prompts.governing_law_reader_prompt(),
            prompt_name="government_form",
            response_schema=GovernmentFormAnswer,
            content=f"{case['law']}\n\n{question}",
        )
    except (ValueError, requests.RequestException) as error:
        print(f"Case '{case['id']}': unanswered, {type(error).__name__}: {error}")
        return None
    return GovernmentFormAnswer.model_validate(response)


async def run_case(case: dict) -> dict:
    answer = await ask(case)
    saved = saved_form(case, answer) if answer else None
    result = {
        "expected": case["expected"]["expected"],
        "saved": saved,
        "right": saved == case["expected"]["expected"],
        # The form right but its quote refused: the quote check, not the reading, failed.
        "quote_refused": answer is not None and answer.government_form == case["expected"]["expected"] != NOT_SETTLED and saved == NOT_SETTLED,
        "answer": answer.model_dump(mode="json") if answer else None,
    }
    with open(f"{case['case_path']}/{MODEL_NAME}-actual.yml", "w", encoding="utf-8") as f:
        yaml.safe_dump(result, f, sort_keys=False, allow_unicode=True)
    return result


def _write_report(results_by_case: dict[str, dict], elapsed_seconds: float) -> dict:
    all_costs = cost_utils.get_cost_tracker(_EVAL_RUN_ID)
    results = list(results_by_case.values())
    by_expected: dict[str, dict[str, int]] = {}
    for result in results:
        tally = by_expected.setdefault(result["expected"], {"right": 0, "total": 0})
        tally["total"] += 1
        tally["right"] += result["right"]
    summary = {
        "cases_right": sum(result["right"] for result in results) / len(results),
        "quotes_refused": sum(result["quote_refused"] for result in results),
    }
    cost_summary = {
        "model": all_costs[0].model if all_costs else None,
        "elapsed_seconds": elapsed_seconds,
        "total_input_tokens": sum(c.input_tokens for c in all_costs),
        "total_cached_input_tokens": sum(c.cached_input_tokens for c in all_costs),
        "total_output_tokens": sum(c.output_tokens for c in all_costs),
        "total_cost_usd": float(cost_utils.sum_cost(all_costs)),
    }
    os.makedirs(EVALS_DIR, exist_ok=True)
    run = record_run(EVALS_DIR, governing_law_prompts.governing_law_reader_prompt())
    record_history(
        EVALS_DIR,
        MODEL_NAME,
        run,
        summary,
        cost_summary,
        {case_id: float(result["right"]) for case_id, result in results_by_case.items()},
        accuracy={},
        mismatches=None,
    )
    write_pass_fail_report(
        EVALS_DIR,
        MODEL_NAME,
        run,
        cost_summary,
        total_cases=len(results),
        failed_cases=[
            {"case_id": case_id, "expected": result["expected"], "saved": result["saved"], "answer": result["answer"]}
            for case_id, result in results_by_case.items()
            if not result["right"]
        ],
        **summary,
        by_expected=by_expected,
    )
    return summary


@pytest.mark.asyncio
async def test_governing_form_eval():
    start_time = time.time()
    results = await gather_capped([lambda case=case: run_case(case) for case in _eval_cases], limit=CASES_AT_ONCE)
    elapsed_seconds = round(time.time() - start_time, 2)
    case_results: list[dict] = []
    for result in results:
        if isinstance(result, BaseException):
            raise result
        case_results.append(result)

    summary = _write_report({case["id"]: result for case, result in zip(_eval_cases, case_results)}, elapsed_seconds)
    print(f"forms right {summary['cases_right']:.0%}; {summary['quotes_refused']} right forms whose quote was refused")
    assert summary["cases_right"] == 1.0, f"Forms answered wrong: see {EVALS_DIR}/{MODEL_NAME}-eval-report.yml"
