"""Which governing body grounded Gemini names for a place, among config's bodies for its forms, against what the
place's own site calls it. Cases: plans/scripts/2026-12-04-governing-body-eval-cases.py. A wrong body is what
matters: pipeline 2 keeps the answer, so undecided ("none") falls back to the form question and is reported apart.
"""

import asyncio
import os
import pathlib
import time

import pytest
import yaml

import services.google_gemini.llm as gemini_llm
import services.google_gemini.prompts as gemini_prompts
from eval_utils import gemini_model_fallbacks, record_history, record_run, write_pass_fail_report
from utils import cost_utils

pytestmark = [pytest.mark.evals]

EVAL_CASES_DIR = "tests/prompts/datasets/local/governing_body"
EVALS_DIR = "tests/prompts/tests/evals/governing_body"
MODEL_NAME = "gemini"
_EVAL_RUN_ID = "run-eval"
WRONG = "wrong"
UNDECIDED = "undecided"


def load_cases(base_dir: str) -> list[dict]:
    cases = []
    for case_dir in sorted(pathlib.Path(base_dir).iterdir()):
        expected_path = case_dir / "expected.yml"
        if expected_path.exists():
            cases.append(
                {"id": case_dir.name, "case_path": str(case_dir), "expected": yaml.safe_load(expected_path.read_text())}
            )
    return cases


_eval_cases = load_cases(EVAL_CASES_DIR)


def prompt_for(expected: dict) -> str:
    return gemini_prompts.governing_body_prompt(expected["jurisdiction_ocdid"], expected["name"], expected["bodies"])


async def run_eval(case: dict) -> dict:
    expected = case["expected"]
    response = await gemini_llm.run_prompt(
        pipeline_run_id=_EVAL_RUN_ID,
        jurisdiction_ocdid=expected["jurisdiction_ocdid"],
        prompt=prompt_for(expected),
        prompt_name="governing_body",
        model_fallbacks=gemini_model_fallbacks(gemini_llm.MODEL_FALLBACKS),
    )
    actual = {key: (response or {}).get(key) for key in ("body", "url", "quote")}
    with open(f"{case['case_path']}/{MODEL_NAME}-actual.yml", "w", encoding="utf-8") as f:
        yaml.safe_dump(actual, f, sort_keys=False)
    print(f"{case['id']}: {outcome(expected, actual) or 'right'} ({actual['body']})", flush=True)
    return actual


def outcome(expected: dict, actual: dict) -> str | None:
    """None when right; an answer outside the offered bodies counts as undecided, as pipeline 2 would treat it."""
    if actual["body"] == expected["governing_body"]:
        return None
    if actual["body"] not in expected["bodies"]:
        return UNDECIDED
    return WRONG


def _write_report(failed_cases: list[dict], elapsed_seconds: float) -> None:
    all_costs = cost_utils.get_cost_tracker(_EVAL_RUN_ID)
    cost_summary = {
        "model": all_costs[0].model if all_costs else None,
        "elapsed_seconds": elapsed_seconds,
        "total_input_tokens": sum(c.input_tokens for c in all_costs),
        "total_output_tokens": sum(c.output_tokens for c in all_costs),
        # Grounded Gemini states no cost, so this is 0.0: absent, not measured as free.
        "total_cost_usd": float(cost_utils.sum_cost(all_costs)),
    }
    failed_ids = {f["case_id"] for f in failed_cases}
    by_outcome = {
        kind: sum(1 for failure in failed_cases if failure["outcome"] == kind) for kind in (WRONG, UNDECIDED)
    }
    os.makedirs(EVALS_DIR, exist_ok=True)
    run = record_run(EVALS_DIR, prompt_for(_eval_cases[0]["expected"]))
    record_history(
        EVALS_DIR,
        MODEL_NAME,
        run,
        {"cases_passed": (len(_eval_cases) - len(failed_cases)) / len(_eval_cases)},
        cost_summary,
        {c["id"]: 0.0 if c["id"] in failed_ids else 1.0 for c in _eval_cases},
        accuracy={},
        mismatches=None,
    )
    write_pass_fail_report(
        EVALS_DIR, MODEL_NAME, run, cost_summary, len(_eval_cases), failed_cases, outcomes=by_outcome
    )


@pytest.mark.asyncio
async def test_governing_body_eval():
    start_time = time.time()
    results = await asyncio.gather(*[run_eval(case) for case in _eval_cases])
    elapsed_seconds = round(time.time() - start_time, 2)

    failed_cases = [
        {
            "case_id": case["id"],
            "outcome": outcome(case["expected"], actual),
            "expected": case["expected"]["governing_body"],
            "actual": actual["body"],
            "url": actual["url"],
        }
        for case, actual in zip(_eval_cases, results)
        if outcome(case["expected"], actual) is not None
    ]
    for failure in failed_cases:
        print(f"Case '{failure['case_id']}' failed: {failure}")

    _write_report(failed_cases, elapsed_seconds)
    assert not failed_cases, f"Some cases failed: {failed_cases}"
