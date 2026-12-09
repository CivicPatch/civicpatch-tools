"""Runs every strategy on every scenario and writes the table. Pages come from the tape; one it lacks is fetched
once and kept. Model strategies run three times.
Run in the pipelines container: python -m scripts.crawl_benchmark.run [--no-model]"""

import asyncio
import sys
import time
from decimal import Decimal
from pathlib import Path

from runners.pipeline01_governing_law_collector import fetchers
from utils import cost_utils

from .scenarios import SCENARIOS, Scenario
from .score import score
from .strategies import MODEL_STRATEGIES, STRATEGIES
from .tape import read_tape, read_truth, recording, write_tape

MODEL_RUNS = 3
NO_MODEL = "--no-model"
RESULTS = Path("/app/data/crawl_benchmark_results.md")
HEADER = "| scenario | strategy | run | found / true | extra | requests | model calls | cost USD | seconds |\n|---|---|---|---|---|---|---|---|---|"


async def _row(scenario: Scenario, name: str, run: int, tape: dict) -> str:
    async def live(url: str):
        return await fetchers.fetch(url, by_browser=scenario.by_browser)

    run_id = f"crawl-benchmark-{scenario.name}-{name}-{run}"
    started = time.monotonic()
    try:
        picked = await STRATEGIES[name](scenario, recording(tape, live), run_id)
    except Exception as error:  # noqa: BLE001 - a failed strategy is a row in the table, not the run's end
        return f"| {scenario.name} | {name} | {run} | failed: {type(error).__name__} | | | | | |"
    seconds = time.monotonic() - started
    cost: Decimal = cost_utils.total_cost(run_id)
    result = score(picked.urls, read_truth(scenario.name))
    return (
        f"| {scenario.name} | {name} | {run} | {result.found} / {result.true_parts} | {result.extra} | "
        f"{picked.requests} | {picked.model_calls} | {cost:.5f} | {seconds:.1f} |"
    )


async def main(strategy_names: list[str]) -> None:
    rows = [HEADER]
    for scenario in SCENARIOS:
        tape = read_tape(scenario.name)
        for name in strategy_names:
            runs = MODEL_RUNS if name in MODEL_STRATEGIES else 1
            for run in range(1, runs + 1):
                row = await _row(scenario, name, run, tape)
                print(row, flush=True)
                rows.append(row)
        write_tape(scenario.name, tape)
    RESULTS.write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    free = [name for name in STRATEGIES if name not in MODEL_STRATEGIES]
    asyncio.run(main(free if NO_MODEL in sys.argv else list(STRATEGIES)))
