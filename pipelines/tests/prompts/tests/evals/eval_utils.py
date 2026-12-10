import asyncio
import hashlib
import os
import re
import pathlib
import random
from datetime import datetime, timezone

import yaml
from services.open_router.llm import MODELS_BY_TYPE
from services.open_router.llm import run_prompt as run_together_prompt
from runners.pipeline02_organizations_collector import sections
from shared.schemas import LawKind

# Providers must support `structured_outputs`, NOT merely `response_format` — run_prompt
# sends a json_schema with strict=True. `response_format` alone only means json_object.
# Get that wrong and OpenRouter filters every endpoint out, and since we send
# allow_fallbacks=False the request fails as:
#     404 {"error":{"message":"No endpoints found for deepseek/deepseek-v4-flash"}}
# which reads like a bad model id rather than an unsatisfiable provider constraint.
#
# That is exactly how SiliconFlow ($0.13/$0.28, cheapest of the ones considered) was picked
# and then failed: it advertises response_format but structured_outputs=False.
#
# Only 13 of the 19 v4-flash endpoints qualify. Catalogue read 2026-08-14; re-check with:
#   curl -s https://openrouter.ai/api/v1/models/deepseek/deepseek-v4-flash/endpoints
#
# Parasail was dropped 2026-08-14: it repeatedly hit the repetition loop, once burning
# 734s on a single call before failing JSON validation, and never completed a run.
# DigitalOcean replaces it — cheapest qualifying endpoint, untested so far.
# DeepInfra dropped 2026-08-15. Measured across 9 officials runs it misses 125 values to
# DigitalOcean's 63 and AtlasCloud's 6, and extracts *zero* of the 12 start_dates and 12
# end_dates in the corpus — a capability gap, not variance, reproducing identically every
# run. It is out of production routing (llm.py) for the same reason, so comparing against it
# only bought a permanently red gate and a third of the run cost.
# Model id -> providers to compare it on. To trial a model, add an entry and run the eval with
# EVAL_MODEL=<model id>; production keeps routing to MODELS_BY_TYPE["STANDARD"].
PROVIDERS_BY_MODEL = {
    MODELS_BY_TYPE["STANDARD"]["model"]: [
        f"open_router:{provider}" for provider in MODELS_BY_TYPE["STANDARD"]["providers"]
    ],
    "deepseek/deepseek-v4.1-flash": [
        "open_router:Morph",      # $0.18/$0.72, seed, fp8 — catalogue read 2026-09-16
        "open_router:DeepInfra",  # $0.20/$0.60, seed, fp8
        "open_router:Makora",     # $0.30/$1.20, seed
        "open_router:Wafer",      # $0.30/$1.20, seed
        "open_router:Parasail",   # $0.30/$1.20, seed, fp8
    ],
}
EVAL_MODEL = os.environ.get("EVAL_MODEL", MODELS_BY_TYPE["STANDARD"]["model"])
PROVIDER_COMPARISON = PROVIDERS_BY_MODEL[EVAL_MODEL]
EVAL_GEMINI_MODEL_ENV = "EVAL_GEMINI_MODEL"


def gemini_model_fallbacks(production: list[str]) -> list[str]:
    """EVAL_GEMINI_MODEL=<model id> runs a Gemini eval on that model alone; production keeps llm.py's lists."""
    model = os.environ.get(EVAL_GEMINI_MODEL_ENV)
    return [model] if model else production


# Pinned so a re-run measures the prompt, not the sampler. Two runs of the identical
# prompt against identical fixtures drifted by up to 0.500 (image), 0.154 (url) and 0.133
# (end_date) at the production temperature of 0.2 — larger than any effect a prompt change
# is likely to have. Production stays at 0.2; see the note in llm.py for why the two differ.
#
# This narrows the variance, it does not remove it: v4-flash is MoE behind dynamic
# batching, so expert routing still shifts between runs. Re-measure drift rather than
# assuming these are now reproducible.
EVAL_TEMPERATURE = 0.0
EVAL_SEED = 20260815


def make_provider_client(param, make_prompt_fn):
    provider = param.split(":", 1)[1]
    return {
        "name": f"open_router-{provider}",
        "run_prompt": run_together_prompt,
        "make_prompt": make_prompt_fn,
        "extra_kwargs": {
            "model": EVAL_MODEL,
            "provider_order": [provider],
            "temperature": EVAL_TEMPERATURE,
            "seed": EVAL_SEED,
        },
    }


def _prune_provider_reports(evals_dir: str, providers) -> None:
    """Delete reports for providers this eval no longer runs.

    A dropped provider's report otherwise sits in the directory forever and the dashboard
    renders it as a live column — DeepInfra was dropped from both the comparison and
    production routing on 2026-08-15 and still showed up as a third provider. Same orphan
    problem as the prompt archive.

    A provider that failed this run still counts as participating: erasing its last good
    numbers because one run errored would lose the only record of what it used to score.
    """
    keep = set(providers)
    if not keep:
        return
    for path in pathlib.Path(evals_dir).glob("*-eval-report.yml"):
        if path.name.removesuffix("-eval-report.yml") not in keep:
            path.unlink()


# How many calls one provider may have in flight. Measured 2026-09-18: the coverage eval fired
# every body of every case at once across four providers, which is ~40 full-page calls, and
# OpenRouter returned 504s with `error_type: timeout` — the upstream host queueing, not
# OpenRouter itself. A slower run that finishes beats a fast one that discards its work.
PROVIDER_CONCURRENCY = 4


async def gather_capped(tasks, limit: int = PROVIDER_CONCURRENCY):
    """`asyncio.gather` with a ceiling on how many run at once, exceptions returned not raised.

    Takes thunks rather than coroutines so nothing starts before its turn: coroutines passed to
    `gather` are all scheduled immediately, which is the thing being capped.
    """
    semaphore = asyncio.Semaphore(limit)

    async def run(thunk):
        async with semaphore:
            return await thunk()

    return await asyncio.gather(*(run(t) for t in tasks), return_exceptions=True)


REPORT_SUFFIX = "-eval-report.yml"


def write_pass_fail_report(
    evals_dir: str, model_name: str, run: dict, cost_summary: dict, total_cases: int, failed_cases: list[dict], **extra
) -> str:
    """The report the dashboard finds an eval by: `dashboard_data.eval_dirs` shows any folder
    whose report has `failed_cases`, so writing through here is what puts an eval on it. Each
    failed case is a dict with at least `case_id`; `extra` is the eval's own fields."""
    path = os.path.join(evals_dir, f"{model_name}{REPORT_SUFFIX}")
    report = {
        "run": run,
        "cost_summary": cost_summary,
        "total_cases": total_cases,
        # Distinct ids: an eval may list one case once per field it got wrong.
        "passed_cases": total_cases - len({failed["case_id"] for failed in failed_cases}),
        "failed_cases": failed_cases,
        **extra,
    }
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(report, f, sort_keys=False, allow_unicode=True)
    return path


def record_provider_failure(evals_dir: str, provider: str, error: str) -> None:
    """Append a run that produced no numbers, so the gap is visible as a failure rather than
    as a provider that quietly stopped appearing.

    `comparison.yml` already names it, but that file is overwritten every run: without this the
    only record of a provider timing out is whichever run happened last.
    """
    path = pathlib.Path(evals_dir) / "history.yml"
    existing = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider": provider,
        "error": error,
        "scores": {},
        "cases": {},
    }
    runs = _keep_recent(existing.get("runs") or [], entry, HISTORY_DEPTH)
    path.write_text(yaml.safe_dump({"runs": runs}, sort_keys=False), encoding="utf-8")


def write_comparison_report(evals_dir, comparison, failures):
    """`failures` is written even when empty so an all-failed run explains itself:
    `providers: {}` alone reads as "no data" rather than "every provider blew up"."""
    os.makedirs(evals_dir, exist_ok=True)
    comparison_path = os.path.join(evals_dir, "comparison.yml")
    with open(comparison_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(
            {"providers": comparison, "failures": failures}, f, sort_keys=False
        )
    print(f"Saved comparison report to {comparison_path}")
    _prune_provider_reports(evals_dir, set(comparison) | set(failures))


_LABEL = re.compile(r"^[ \t]*[A-Z][A-Za-z][A-Za-z /]{1,40}:[ \t]*$")


def _dangling_labels(prompt: str) -> list[str]:
    """Labels with no value and nothing on the line after — an un-substituted placeholder.

    A heading that introduces a list ("Only extract officials from:") also has an empty
    colon, so the following line is what separates the two: a heading is followed by its
    content, a blanked interpolation by nothing.

    This catches half the failure mode. An *optional* block built as
    `f"...{x}" if x else ""` vanishes entirely when x is falsy, and a missing line is
    indistinguishable from one that legitimately does not apply — that is why the convention
    is to archive with a marker (`<page url, per case>`) rather than a real or empty value.
    """
    lines = prompt.splitlines()
    return [
        line.strip()
        for i, line in enumerate(lines)
        if _LABEL.match(line) and not (lines[i + 1].strip() if i + 1 < len(lines) else "")
    ]


def record_run(evals_dir: str, prompt: str) -> dict:
    """Stamp a report with when it ran and which prompt text produced it.

    The prompt is written once to `_prompts/<sha>.txt` and referenced by hash rather than
    inlined into every provider's report — the officials prompt alone is ~110 lines, and
    three copies per run would bury the numbers. Hashing also makes the directory a history
    of prompt versions: a score that moved between runs is attributable to a prompt change
    or not, which is the whole reason for recording it.
    """
    blank = _dangling_labels(prompt)
    if blank:
        raise ValueError(
            "Refusing to archive a prompt with un-substituted placeholders: "
            + ", ".join(repr(b) for b in blank)
            + ". Pass a marker such as '<page url, per case>' rather than an empty value — "
            "the archive is the record of what produced these numbers."
        )

    digest = _archive_prompt_text(evals_dir, prompt)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prompt_sha256": digest,
        "prompt_file": f"_prompts/{digest}.txt",
    }


def _archive_prompt_text(evals_dir: str, text: str) -> str:
    """Write `text` to `_prompts/<hash>.txt` unless it is already there; return the hash."""
    directory = pathlib.Path(evals_dir) / "_prompts"
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    path = directory / f"{digest}.txt"
    if not path.exists():
        path.write_text(text, encoding="utf-8")
    return digest


# Page covers asks one prompt per body, so its case prompts are keyed "<case id>|<body>".
CASE_PROMPT_KEY_SEPARATOR = "|"


def archive_case_prompts(evals_dir: str, prompts: dict[str, str]) -> dict[str, str]:
    """Each case's exact prompt, stored once by hash beside the template; case key -> hash.

    The template shows placeholders; this is what each case was actually sent, so the dashboard
    can show a case's real prompt without re-deriving it, and a case deleted later keeps it.
    """
    return {key: _archive_prompt_text(evals_dir, prompt) for key, prompt in sorted(prompts.items())}


HISTORY_DEPTH = 30


def _delete_files_not_named(directory: pathlib.Path, pattern: str, keep: set[str]) -> None:
    for path in directory.glob(pattern):
        if path.name not in keep:
            path.unlink()


def _prune_prompt_archive(evals_dir: str, runs: list) -> None:
    """An empty history means nothing recorded yet, so it must not delete the current prompt."""
    if not runs:
        return
    keep = {f"{run.get('prompt_sha256')}.txt" for run in runs}
    for run in runs:
        keep.update(f"{digest}.txt" for digest in (run.get("case_prompts") or {}).values())
    _delete_files_not_named(pathlib.Path(evals_dir) / "_prompts", "*.txt", keep)


def _lineage(run: dict) -> tuple:
    return (run.get("model"), run.get("provider"))


def _keep_recent(runs: list[dict], entry: dict, depth: int) -> list[dict]:
    """Per (model, provider): keyed on provider alone, a new model's runs evict the retired one's."""
    key = _lineage(entry)
    others = [r for r in runs if _lineage(r) != key]
    mine = [r for r in runs if _lineage(r) == key] + [entry]
    return sorted(others + mine[-depth:], key=lambda r: (r.get("provider") or "", r.get("timestamp") or ""))


DISPOSITIONS = ("correct", "missing", "spurious", "wrong")


def _dispositions(accuracy: dict) -> dict:
    """f1 alone can't tell a model that started hallucinating from one that started missing."""
    return {
        field: {name: counts[name] for name in DISPOSITIONS}
        for field, counts in sorted(accuracy.items())
    }


def _mismatches_file(timestamp: str, provider: str) -> str:
    stamp = datetime.fromisoformat(timestamp).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"_runs/{stamp}-{provider}.yml"


def _write_mismatches(evals_dir: str, entry: dict, mismatches: dict) -> str:
    relative = _mismatches_file(entry["timestamp"], entry["provider"])
    path = pathlib.Path(evals_dir) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"mismatches": mismatches}, sort_keys=True), encoding="utf-8")
    return relative


def _prune_run_archive(evals_dir: str, runs: list) -> None:
    if not runs:
        return
    keep = {pathlib.Path(run["mismatches_file"]).name for run in runs if run.get("mismatches_file")}
    _delete_files_not_named(pathlib.Path(evals_dir) / "_runs", "*.yml", keep)


def record_history(
    evals_dir: str,
    provider: str,
    run: dict,
    scores: dict,
    cost: dict,
    cases: dict | None = None,
    *,
    accuracy: dict,
    mismatches: dict | None,
    case_prompts: dict[str, str] | None = None,
) -> None:
    """Append this run to `history.yml`, keeping the last HISTORY_DEPTH per (model, provider).

    A single run cannot tell you whether a prompt edit helped. Measured 2026-08-15, two
    identical runs of the identical prompt drifted by up to 0.267 (end_date) and 0.154
    (url) — larger than most effects worth detecting. Keeping a short history lets a score
    be read against its own spread, and grouping by `prompt_sha256` turns "before and after"
    into a comparison of two samples rather than two numbers.

    `cases` is a per-case score, kept so a run can be diffed against the previous one. An
    aggregate that falls 0.03 says nothing about whether one case collapsed or five drifted
    slightly, and those call for opposite responses.

    Truncated rather than unbounded: the point is the recent trend, and an ever-growing YAML
    committed on every run is its own problem.

    `mismatches` is None for an eval that doesn't record them; `{}` is a run that had none.
    `case_prompts` is `archive_case_prompts`' case key -> prompt hash.
    """
    path = pathlib.Path(evals_dir) / "history.yml"
    existing = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    entry = {
        "timestamp": run.get("timestamp"),
        "provider": provider,
        "model": cost.get("model"),
        "prompt_sha256": run.get("prompt_sha256"),
        "cost_usd": cost.get("total_cost_usd"),
        "elapsed_seconds": cost.get("elapsed_seconds"),
        "scores": {k: v for k, v in sorted(scores.items()) if v is not None},
        "cases": dict(sorted((cases or {}).items())),
        "dispositions": _dispositions(accuracy),
    }
    if case_prompts is not None:
        entry["case_prompts"] = case_prompts
    if mismatches is not None:
        entry["mismatches_file"] = _write_mismatches(evals_dir, entry, mismatches)
    runs = _keep_recent(existing.get("runs") or [], entry, HISTORY_DEPTH)
    path.write_text(yaml.safe_dump({"runs": runs}, sort_keys=False), encoding="utf-8")
    _prune_run_archive(evals_dir, runs)
    _prune_prompt_archive(evals_dir, runs)


# A case's expected.yml says `generated: true` when a script wrote it rather than a person.
GENERATED_KEY = "generated"
SAMPLE_SIZE_ENV = "EVAL_SAMPLE"
SAMPLE_SEED_ENV = "EVAL_SEED"
# Enough generated cases for about ±10 points on a pass rate, on top of every hand-written case.
DEFAULT_SAMPLE_SIZE = 40
# `EVAL_SAMPLE=all` runs every generated case, e.g. before merging a prompt change.
ALL_CASES = "all"


def sample_generated_cases(cases: list[dict], sample_size: int | None, seed: int) -> list[dict]:
    """Every hand-written case, plus `sample_size` generated ones picked at random.

    Hand-written cases are the regression anchor and always run. The seed is fixed by default so
    two runs pick the same generated cases and their reports compare; change it to look elsewhere.
    None keeps every case.
    """
    if sample_size is None:
        return cases
    written = [case for case in cases if not case["expected"].get(GENERATED_KEY)]
    generated = sorted(
        (case for case in cases if case["expected"].get(GENERATED_KEY)), key=lambda case: case["id"]
    )
    if sample_size >= len(generated):
        return written + generated
    return written + random.Random(seed).sample(generated, sample_size)


def sample_settings() -> tuple[int | None, int]:
    """`EVAL_SAMPLE` and `EVAL_SEED` from the environment. Unset samples the default; `all` samples
    nothing out."""
    raw_size = os.environ.get(SAMPLE_SIZE_ENV, str(DEFAULT_SAMPLE_SIZE))
    size = None if raw_size == ALL_CASES else int(raw_size)
    return size, int(os.environ.get(SAMPLE_SEED_ENV, "0"))



def law_as_read(text: str, source_url: str) -> str:
    """A charter as the role eval sends it: titled only when cut to its sections."""
    read = text_as_read(text, source_url, LawKind.CHARTER)
    return read if read == text else "# Charter\n\n" + read


def text_as_read(text: str, source_url: str, kind: LawKind) -> str:
    """As SELECT_SECTIONS reads one law: whole when it fits or its publisher has no section format,
    else its government sections, the pick's free and repeatable stand-in."""
    if sections.fits_whole(text):
        return text
    found = sections.split_sections([sections.GoverningLawPage(id="eval", source_url=source_url, kind=kind, text=text)])
    if not found:
        return text
    return sections.joined(sections.keyword_sections(found))
