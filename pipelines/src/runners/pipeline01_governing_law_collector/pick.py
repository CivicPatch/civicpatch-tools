"""A law's parts, from its table of contents: a publisher's or legislature's fixed rule, else the links below or
beside the table of contents, else one model call over the page's links. None found means the page is the whole
law (`plans/research/crawl-benchmark/2026-12-08-report.md`)."""

import json
from typing import List

from pydantic import BaseModel, ValidationError
from services.open_router import llm, prompts
from shared.schemas import LawKind, SavedLaw
from shared.utils.run_reports import TriedReason
from utils.log_utils import PipelineRunLogger
from utils.page_links import PageLink, page_links

from . import parts, read
from .schemas import FetchedPage

PROMPT_NAME = "law_parts"
KIND_WORDS = {
    LawKind.CONSTITUTION: "constitution",
    LawKind.STATUTE: "statutes",
    LawKind.CHARTER: "charter",
    LawKind.CODE: "code of ordinances",
    LawKind.OPTIONAL_PLAN: "adopted optional plan of government",
    LawKind.BALLOT_MEASURE: "ballot measures",
}


def law_name(law: SavedLaw, place: str, jurisdiction_ocdid: str) -> str:
    """How the model is told which law it reads: its own name, else its kind and whose it is. A state's law on a
    place's run is the state's."""
    if law.name is not None:
        return law.name
    owner = place if law.jurisdiction_ocdid == jurisdiction_ocdid else "the state"
    return f"the {KIND_WORDS[law.kind]} of {owner}"


class LinkIds(BaseModel):
    links: List[str]


class Unpicked(read.Unread):
    def __init__(self, url: str, why: str):
        self.why = why
        super().__init__(url, TriedReason.PARTS_UNPICKED)


async def pick(
    page: FetchedPage, law_name: str, pipeline_run_id: str, jurisdiction_ocdid: str, logger: PipelineRunLogger
) -> List[str]:
    """Raises Unread, or Unpicked when the parts can't be trusted."""
    found = await _found(page, law_name, pipeline_run_id, jurisdiction_ocdid, logger)
    if len(found) > parts.MAX_PARTS:
        raise Unpicked(page.url, f"{len(found)} parts, past the cap of {parts.MAX_PARTS}")
    return found


async def _found(
    page: FetchedPage, law_name: str, pipeline_run_id: str, jurisdiction_ocdid: str, logger: PipelineRunLogger
) -> List[str]:
    code = parts.ecode360_code(page.url)
    if code is not None:
        toc_url = parts.ecode360_toc_url(code)
        toc = await read.fetch(toc_url, logger)
        try:
            return parts.ecode360_parts(code, json.loads(toc.body))
        except ValueError as unparsed:
            raise read.Unread(toc_url, TriedReason.FAILED) from unparsed
    links = [link for link in page_links(page.body, page.url) if not parts.is_the_page(link.url, page.url)]
    adapter = parts.link_adapter(page.url)
    if adapter is not None:
        return adapter(page.url, links)
    below = parts.under_path(page.url, links)
    if below:
        return below
    return await _asked(page.url, links, law_name, pipeline_run_id, jurisdiction_ocdid)


async def _asked(url: str, links: List[PageLink], law_name: str, pipeline_run_id: str, jurisdiction_ocdid: str) -> List[str]:
    """One attempt: an answer that doesn't parse, or that picks most of the links, is an issue, never a retry."""
    if not links:
        return []
    try:
        answer = await llm.run_prompt(
            pipeline_run_id,
            jurisdiction_ocdid,
            prompts.law_parts_prompt(law_name),
            PROMPT_NAME,
            response_schema=LinkIds,
            content=parts.link_lines(links),
            temperature=0,
            source_url=url,
            not_retried=(ValidationError,),
        )
    except ValidationError as invalid:
        raise Unpicked(url, f"the model's answer did not parse: {invalid.error_count()} error(s)") from invalid
    picked = parts.links_named(answer.links, links)
    if parts.is_runaway_pick(len(picked), len(links)):
        raise Unpicked(url, f"the model picked {len(picked)} of {len(links)} links")
    return picked
