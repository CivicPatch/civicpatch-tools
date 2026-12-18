"""Contract: a case passes when the text FIND_RULES names holds a labelled passage for each role but its known misses."""

import os
import pathlib
import time

import pytest
import yaml

import services.open_router.governing_law_prompts as governing_law_prompts
from eval_utils import record_history, record_run, write_pass_fail_report
from utils.concurrency import gather_capped
from runners.pipeline02_organizations_collector import find_rules as find_rules_loop
from runners.pipeline02_organizations_collector.sections import GoverningLawPage
from shared.schemas import JurisdictionLevel, LawKind
from shared.utils.config_utils import load_pipeline_run_limits
from shared.utils.id_utils import parse_jurisdiction_ocdid
from utils import cost_utils
from utils.log_utils import get_pipeline_run_logger

pytestmark = [pytest.mark.evals]

EVAL_CASES_DIR = "tests/prompts/datasets/local/find_rules"
STATUTES_DIR = f"{EVAL_CASES_DIR}/_statutes"
LAW_CASES_DIR = "tests/prompts/datasets/local/governing_role"
EVALS_DIR = "tests/prompts/tests/evals/find_rules"
MODEL_NAME = "open_router"
STATUTE_INDEX = "index.yml"
CHARTER = "charter city"
TOWN = "general-law town"
COUNTY = "county"
_LOG_JURISDICTION = "ocd-jurisdiction/country:us/state:nh/place:eval/government"


def load_cases() -> tuple[list[dict], list[dict]]:
    runnable: list[dict] = []
    waiting: list[dict] = []
    for case_dir in sorted(pathlib.Path(EVAL_CASES_DIR).iterdir()):
        expected_path = case_dir / "expected.yml"
        if not expected_path.exists():
            continue
        expected = yaml.safe_load(expected_path.read_text())
        case = {"id": case_dir.name, "case_path": str(case_dir), "expected": expected, "kind": place_kind(expected)}
        why = waiting_on(expected)
        if why:
            waiting.append({**case, "why": why})
            continue
        runnable.append({**case, "pages": case_pages(case_dir.name, expected)})
    return runnable, waiting


def place_kind(expected: dict) -> str:
    if expected["law_case"]:
        return CHARTER
    if parse_jurisdiction_ocdid(expected["jurisdiction_ocdid"]).level == JurisdictionLevel.COUNTIES:
        return COUNTY
    return TOWN


def waiting_on(expected: dict) -> str:
    if not expected["confirmed"]:
        return "labels not yet confirmed by a person"
    statute = expected["statute"]
    if statute and not (pathlib.Path(STATUTES_DIR) / statute / STATUTE_INDEX).exists():
        return f"statute {statute} not exported"
    return ""


def case_pages(case_id: str, expected: dict) -> list[GoverningLawPage]:
    pages: list[GoverningLawPage] = []
    if expected["law_case"]:
        charter = (pathlib.Path(LAW_CASES_DIR) / expected["law_case"] / "input.md").read_text()
        pages.append(GoverningLawPage(id=case_id, source_url=case_id, kind=LawKind.CHARTER, text=charter, form_of_government=None))
    if expected["statute"]:
        statute_dir = pathlib.Path(STATUTES_DIR) / expected["statute"]
        for chapter in yaml.safe_load((statute_dir / STATUTE_INDEX).read_text())["statute"]:
            pages.append(
                GoverningLawPage(
                    id=chapter["file"],
                    source_url=chapter["source_url"],
                    kind=LawKind.STATUTE,
                    text=(statute_dir / chapter["file"]).read_text(),
                    form_of_government=chapter["form_of_government"],
                )
            )
    return pages


def score(expected: dict, named: str) -> dict:
    flat = " ".join(named.split())
    missed: list[str] = []
    for role, passages in expected["covering"].items():
        found = [passage for passage in passages if " ".join(passage.split()) in flat]
        if not found:
            missed.append(role)
    known = expected.get("known_misses", {})
    return {
        "roles": len(expected["covering"]),
        "covered": len(expected["covering"]) - len(missed),
        "missed": missed,
        "unexpected_misses": [role for role in missed if role not in known],
    }


async def run_case(case: dict) -> dict:
    expected = case["expected"]
    run_id = f"run-eval-find-rules-{case['id']}"
    question = governing_law_prompts.find_rules_question(
        expected["name"], [(ask["organization_name"], ask["role_label"]) for ask in expected["asks"]]
    )
    try:
        named = await find_rules_loop.find_rules(
            run_id,
            _LOG_JURISDICTION,
            question,
            case["pages"],
            lambda: cost_utils.total_cost(run_id),
            load_pipeline_run_limits().pipeline_run_cap_usd,
            get_pipeline_run_logger(_LOG_JURISDICTION),
        )
        stopped = ""
    except find_rules_loop.RulesNotFound as error:
        named = ""
        stopped = str(error)
    total_chars = sum(len(page.text) for page in case["pages"])
    scored = score(expected, named) if not stopped else {**score(expected, ""), "unexpected_misses": list(expected["covering"])}
    actual = {
        "kind": case["kind"],
        "held_out": expected["held_out"],
        "stopped": stopped,
        "actions": len(cost_utils.get_cost_tracker(run_id)),
        "named_share": round(len(named) / max(total_chars, 1), 4),
        "cost_usd": float(cost_utils.total_cost(run_id)),
        **scored,
    }
    with open(f"{case['case_path']}/{MODEL_NAME}-actual.yml", "w", encoding="utf-8") as f:
        yaml.safe_dump({**actual, "named_text_chars": len(named)}, f, sort_keys=False)
    return actual


def by_kind(results: dict[str, dict]) -> dict[str, dict]:
    kinds: dict[str, dict] = {}
    for result in results.values():
        kind = kinds.setdefault(result["kind"], {"cases": 0, "roles": 0, "covered": 0, "cost_usd": 0.0, "most_actions": 0})
        kind["cases"] += 1
        kind["roles"] += result["roles"]
        kind["covered"] += result["covered"]
        kind["cost_usd"] = round(kind["cost_usd"] + result["cost_usd"], 6)
        kind["most_actions"] = max(kind["most_actions"], result["actions"])
    return kinds


def _write_report(results: dict[str, dict], waiting: list[dict], elapsed_seconds: float) -> None:
    every_call = [call for case_id in results for call in cost_utils.get_cost_tracker(f"run-eval-find-rules-{case_id}")]
    cost_summary = {
        "model": every_call[0].model if every_call else None,
        "elapsed_seconds": elapsed_seconds,
        "total_input_tokens": sum(call.input_tokens for call in every_call),
        "total_output_tokens": sum(call.output_tokens for call in every_call),
        "total_cost_usd": float(cost_utils.sum_cost(every_call)),
    }
    open_results = {case_id: result for case_id, result in results.items() if not result["held_out"]}
    held_out = {case_id: result for case_id, result in results.items() if result["held_out"]}
    roles = sum(result["roles"] for result in open_results.values())
    covered = sum(result["covered"] for result in open_results.values())
    os.makedirs(EVALS_DIR, exist_ok=True)
    run = record_run(EVALS_DIR, governing_law_prompts.find_rules_prompt())
    record_history(
        EVALS_DIR,
        MODEL_NAME,
        run,
        {"roles_covered": covered / max(roles, 1)},
        cost_summary,
        {case_id: result["covered"] / max(result["roles"], 1) for case_id, result in results.items()},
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
            {"case_id": case_id, "missed": result["unexpected_misses"], "stopped": result["stopped"]}
            for case_id, result in results.items()
            if result["unexpected_misses"]
        ],
        roles_covered=f"{covered}/{roles}",
        held_out=held_out,
        by_kind=by_kind(results),
        waiting={case["id"]: case["why"] for case in waiting},
        cases=results,
    )


@pytest.mark.asyncio
async def test_find_rules_eval():
    runnable, waiting = load_cases()
    for case in waiting:
        print(f"Case '{case['id']}' not run: {case['why']}")
    start_time = time.time()
    answers = await gather_capped([lambda case=case: run_case(case) for case in runnable])
    elapsed_seconds = round(time.time() - start_time, 2)
    results: dict[str, dict] = {}
    for case, answer in zip(runnable, answers):
        if isinstance(answer, BaseException):
            raise answer
        results[case["id"]] = answer
        print(f"Case '{case['id']}' ({case['kind']}): {answer['covered']}/{answer['roles']} roles, {answer['actions']} actions, ${answer['cost_usd']:.4f} {answer['stopped']}")
    _write_report(results, waiting, elapsed_seconds)
    failed = [case_id for case_id, result in results.items() if result["unexpected_misses"]]
    assert not failed, f"Cases missing a role's passage: {failed}"
