"""Ways to pick a law's parts from its table of contents. Pure pickers take the page's links; the shells fetch
through the tape and call the model."""

import json
import re
from typing import Any, Awaitable, Callable, Dict, List
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict
from services.open_router import llm
from utils.page_links import PageLink, page_links

from .scenarios import Scenario
from .tape import Fetch

ECODE360_TOC = "https://ecode360.com/toc/"
ECODE360_BASE = "https://ecode360.com"
ECODE360_CHAPTER = "chapter"
RESERVED = "(Reserved)"
PROMPT_PICK = "crawl_benchmark_pick_parts"
PROMPT_PATTERN = "crawl_benchmark_url_pattern"
# The model helpers log per place; the benchmark is none.
BENCHMARK_OCDID = "ocd-jurisdiction/country:us/state:zz/place:crawl_benchmark/government"


class Picked(BaseModel):
    model_config = ConfigDict(frozen=True)

    urls: List[str]
    requests: int
    model_calls: int


Strategy = Callable[[Scenario, Fetch, str], Awaitable[Picked]]


def _path_prefixes(table_of_contents: str) -> List[str]:
    """Below the page itself first, then beside it: `/charter` holds `/charter/article-1`, while
    `/charter/index.htm` sits beside `/charter/article_1.htm`."""
    path = urlparse(table_of_contents).path
    below = path.rstrip("/") + "/"
    beside = path[: path.rfind("/") + 1]
    return [below, beside]


def _is_the_page(url: str, table_of_contents: str) -> bool:
    return url.rstrip("/") == table_of_contents.rstrip("/")


def under_path(table_of_contents: str, links: List[PageLink]) -> List[str]:
    host = urlparse(table_of_contents).netloc.lower()
    same_host = [link for link in links if urlparse(link.url).netloc.lower() == host]
    for prefix in _path_prefixes(table_of_contents):
        under = [
            link.url
            for link in same_host
            if urlparse(link.url).path.startswith(prefix) and not _is_the_page(link.url, table_of_contents)
        ]
        if under:
            return under
    return []


def matching(pattern: str, links: List[PageLink]) -> List[str]:
    """A pattern the model wrote that does not compile picks nothing."""
    try:
        compiled = re.compile(pattern)
    except re.error:
        return []
    return [link.url for link in links if compiled.search(link.url)]


def ecode360_chapters(toc: Dict[str, Any]) -> List[str]:
    chapters: List[str] = []
    for child in toc.get("children") or []:
        if child.get("type") == ECODE360_CHAPTER and child.get("title") != RESERVED:
            chapters.append(f"{ECODE360_BASE}{child['href']}")
        chapters.extend(ecode360_chapters(child))
    return chapters


def code_of(table_of_contents: str) -> str:
    return urlparse(table_of_contents).path.strip("/").split("/")[0]


# Fixed adapters: one rule per publisher or legislature, no model.
ADAPTER_PATTERNS = {
    "amlegal_sf_charter": r"/codes/san_francisco/latest/sf_charter/0-0-0-\d+$",
    "ca_constitution": r"codes_displayexpandedbranch\.xhtml\?tocCode=CONS",
    "vt_statutes_title_24": r"/statutes/chapter/24/\w+$",
}


async def _links(scenario: Scenario, fetch: Fetch) -> List[PageLink]:
    page = await fetch(scenario.table_of_contents)
    if page is None:
        return []
    return page_links(page.body, page.url)


async def adapter(scenario: Scenario, fetch: Fetch, _run_id: str) -> Picked:
    if scenario.name == "ecode360_town_code":
        toc = await fetch(f"{ECODE360_TOC}{code_of(scenario.table_of_contents)}")
        urls = ecode360_chapters(json.loads(toc.body)) if toc else []
        return Picked(urls=urls, requests=1, model_calls=0)
    pattern = ADAPTER_PATTERNS.get(scenario.name)
    if pattern is None:
        return Picked(urls=[], requests=0, model_calls=0)
    return Picked(urls=matching(pattern, await _links(scenario, fetch)), requests=1, model_calls=0)


async def path_rule(scenario: Scenario, fetch: Fetch, _run_id: str) -> Picked:
    links = await _links(scenario, fetch)
    return Picked(urls=under_path(scenario.table_of_contents, links), requests=1, model_calls=0)


class PartIndexes(BaseModel):
    indexes: List[int]


class UrlPattern(BaseModel):
    pattern: str


def link_lines(links: List[PageLink]) -> str:
    return "\n".join(f"{index}\t{link.url}\t{link.text[:100]}" for index, link in enumerate(links))


def pick_prompt(description: str, table_of_contents: str) -> str:
    return (
        f"The page {table_of_contents} is the table of contents of {description}. Below are links on it that a "
        "path rule did not already take, one per line: index, url, link text. Answer the indexes of the links "
        "that lead to a part of that law's own text: an article, chapter, section, amendment or a document "
        "holding them. Not navigation, news, forms, other laws or other places' pages. "
        'Answer JSON: {"indexes": [..]}.'
    )


def pattern_prompt(description: str, table_of_contents: str) -> str:
    return (
        f"The page {table_of_contents} is the table of contents of {description}. Below are all its links, one "
        "per line: index, url, link text. Write one Python regular expression that, searched in a url, matches "
        "the links to the parts of that law's own text and no others. It will be reused on later versions of "
        'this page, so match the url shape, not a list of urls. Answer JSON: {"pattern": "..."}.'
    )


async def path_then_model(scenario: Scenario, fetch: Fetch, run_id: str) -> Picked:
    links = await _links(scenario, fetch)
    taken = under_path(scenario.table_of_contents, links)
    asked = [link for link in links if link.url not in taken and not _is_the_page(link.url, scenario.table_of_contents)]
    answer = await llm.run_prompt(
        run_id, BENCHMARK_OCDID, pick_prompt(scenario.description, scenario.table_of_contents), PROMPT_PICK,
        response_schema=PartIndexes, content=link_lines(asked), temperature=0,
    )
    picked = [asked[index].url for index in answer.indexes if 0 <= index < len(asked)]
    return Picked(urls=[*taken, *picked], requests=1, model_calls=1)


async def model_pattern(scenario: Scenario, fetch: Fetch, run_id: str) -> Picked:
    links = await _links(scenario, fetch)
    answer = await llm.run_prompt(
        run_id, BENCHMARK_OCDID, pattern_prompt(scenario.description, scenario.table_of_contents), PROMPT_PATTERN,
        response_schema=UrlPattern, content=link_lines(links), temperature=0,
    )
    return Picked(urls=matching(answer.pattern, links), requests=1, model_calls=1)


STRATEGIES: Dict[str, Strategy] = {
    "adapter": adapter,
    "path_rule": path_rule,
    "path_then_model": path_then_model,
    "model_pattern": model_pattern,
}
MODEL_STRATEGIES = ("path_then_model", "model_pattern")
