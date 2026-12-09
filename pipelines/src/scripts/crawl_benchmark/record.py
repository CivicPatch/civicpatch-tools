"""Records each scenario's table of contents, then lists its links for labelling the true parts.
Run in the pipelines container: python -m scripts.crawl_benchmark.record [scenario ...]"""

import asyncio
import sys

from runners.pipeline01_governing_law_collector import fetchers
from utils.page_links import page_links

from .scenarios import SCENARIOS, Scenario
from .tape import read_tape, recording, write_tape


async def record(scenario: Scenario) -> None:
    tape = read_tape(scenario.name)

    async def live(url: str):
        return await fetchers.fetch(url, by_browser=scenario.by_browser)

    page = await recording(tape, live)(scenario.table_of_contents)
    write_tape(scenario.name, tape)
    assert page is not None
    print(f"== {scenario.name}: {page.url} ({len(page.body)} bytes)")
    for link in page_links(page.body, page.url):
        print(f"{link.url}\t{link.text[:80]}")


async def main(names: list[str]) -> None:
    for scenario in SCENARIOS:
        if names and scenario.name not in names:
            continue
        try:
            await record(scenario)
        except Exception as error:  # noqa: BLE001 - one scenario's failure is reported, the rest still record
            print(f"== {scenario.name}: FAILED {type(error).__name__}: {error}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
