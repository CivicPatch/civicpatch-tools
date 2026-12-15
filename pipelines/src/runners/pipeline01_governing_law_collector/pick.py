"""A law's parts, from its table of contents: the site's own rule (`law_sites`), else the links below or beside the
table of contents, else one model call over the page's links. None found means the page is the whole law
(`plans/research/crawl-benchmark/2026-12-08-report.md`). Each part is its link, titled by the link's text."""

from typing import List

from pydantic import BaseModel, ValidationError
from services.open_router import governing_law_prompts, llm
from shared.schemas import LawKind, SavedLaw
from shared.utils.file_limits import MAX_PARTS
from shared.utils.run_reports import TriedReason
from utils.log_utils import PipelineRunLogger
from utils.page_links import PageLink

from . import law_sites, parts, read
from converters.page import FetchedPage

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
) -> List[PageLink]:
    """Raises Unread, or Unpicked when the parts can't be trusted."""
    found = await _found(page, law_name, pipeline_run_id, jurisdiction_ocdid, logger)
    if len(found) > MAX_PARTS:
        raise Unpicked(page.url, f"{len(found)} parts, past the cap of {MAX_PARTS}")
    return found


async def _found(
    page: FetchedPage, law_name: str, pipeline_run_id: str, jurisdiction_ocdid: str, logger: PipelineRunLogger
) -> List[PageLink]:
    site = law_sites.site_of(page.url)
    if site is not None:
        return await _site_parts(site, page, logger)
    links = parts.links_off_the_page(page)
    below = parts.under_path(page.url, links)
    if below:
        return below
    return await _asked(page.url, links, law_name, pipeline_run_id, jurisdiction_ocdid)


async def _site_parts(site: law_sites.LawSite, page: FetchedPage, logger: PipelineRunLogger) -> List[PageLink]:
    """Raises Unread when the site's listing can't be read, Unpicked when it says the page is no table of contents."""
    source = site.contents_url(page.url)
    listing = page if source == page.url else await read.fetch(source, logger)
    try:
        answer = site.answer(page.url, listing)
    except ValueError as unparsed:
        raise read.Unread(source, TriedReason.FAILED) from unparsed
    match answer:
        case law_sites.Parts(links=links):
            return list(links)
        case law_sites.WholeLaw():
            return []
        case law_sites.NotContents(why=why):
            raise Unpicked(page.url, why)


async def _asked(url: str, links: List[PageLink], law_name: str, pipeline_run_id: str, jurisdiction_ocdid: str) -> List[PageLink]:
    """One attempt: an answer that doesn't parse is an issue, never a retry."""
    if not links:
        return []
    try:
        answer = await llm.run_prompt(
            pipeline_run_id,
            jurisdiction_ocdid,
            governing_law_prompts.law_parts_prompt(law_name),
            PROMPT_NAME,
            response_schema=LinkIds,
            content=parts.link_lines(links),
            temperature=0,
            source_url=url,
            not_retried=(ValidationError,),
        )
    except ValidationError as invalid:
        raise Unpicked(url, f"the model's answer did not parse: {invalid.error_count()} error(s)") from invalid
    return parts.links_named(answer.links, links)
