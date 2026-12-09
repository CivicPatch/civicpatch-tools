"""Every response a crawler asked for, saved once and served after, so each strategy sees the same pages."""

import base64
import json
from pathlib import Path
from typing import Awaitable, Callable, Optional

from pydantic import BaseModel, ConfigDict
from runners.pipeline01_governing_law_collector.schemas import FetchedPage

FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "unit" / "fixtures" / "crawl_benchmark"

Fetch = Callable[[str], Awaitable[Optional[FetchedPage]]]


class Recorded(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    content_type: str
    body_base64: str
    by_browser: bool


class NotRecorded(Exception):
    pass


def tape_path(scenario: str) -> Path:
    return FIXTURES / f"{scenario}.tape.json"


def truth_path(scenario: str) -> Path:
    return FIXTURES / f"{scenario}.truth.txt"


def as_recorded(page: FetchedPage) -> Recorded:
    return Recorded(
        url=page.url,
        content_type=page.content_type,
        body_base64=base64.b64encode(page.body).decode(),
        by_browser=page.by_browser,
    )


def as_page(recorded: Recorded) -> FetchedPage:
    return FetchedPage(
        url=recorded.url,
        content_type=recorded.content_type,
        body=base64.b64decode(recorded.body_base64),
        by_browser=recorded.by_browser,
    )


def read_tape(scenario: str) -> dict[str, Recorded]:
    path = tape_path(scenario)
    if not path.exists():
        return {}
    raw = json.loads(path.read_text())
    return {url: Recorded.model_validate(entry) for url, entry in raw.items()}


def write_tape(scenario: str, tape: dict[str, Recorded]) -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    tape_path(scenario).write_text(json.dumps({url: entry.model_dump() for url, entry in sorted(tape.items())}, indent=1))


def read_truth(scenario: str) -> list[str]:
    lines = truth_path(scenario).read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def replaying(tape: dict[str, Recorded]) -> Fetch:
    """A url the tape lacks raises: a strategy asking for a page no recording holds is a gap to record."""

    async def fetch(url: str) -> Optional[FetchedPage]:
        if url not in tape:
            raise NotRecorded(url)
        return as_page(tape[url])

    return fetch


def recording(tape: dict[str, Recorded], live: Fetch) -> Fetch:
    """Fetches only what the tape lacks, and keeps it."""

    async def fetch(url: str) -> Optional[FetchedPage]:
        if url in tape:
            return as_page(tape[url])
        page = await live(url)
        if page is not None:
            tape[url] = as_recorded(page)
        return page

    return fetch
