from decimal import Decimal
from enum import StrEnum
from typing import Callable, List

from pydantic import BaseModel, ConfigDict

import services.open_router.governing_law_prompts as governing_law_prompts
import services.open_router.llm as open_router_llm
from utils.log_utils import PipelineRunLogger

from .sections import LAW_KIND_TITLES, GoverningLawPage, Section, heading_listing, pages_by_kind, split_sections

MAX_TOOL_CALLS = 24
MAX_RESULT_CHARS = 6_000
MAX_SEARCH_HITS = 20
SNIPPET_CHARS = 160
PROMPT_NAME = "find_rules"
PART_PREFIX = "P"
SECTION_PREFIX = "S"
MARKED = "form of government"
CUT = "\n[cut: read a section for the rest]"


class Action(StrEnum):
    HEADINGS = "headings"
    SEARCH = "search"
    READ = "read"
    DONE = "done"


class FindRulesAction(BaseModel):
    action: Action
    ids: List[str]
    words: str


class LawPart(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    page: GoverningLawPage
    sections: List[Section]


class Turn(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: FindRulesAction
    result: str


class RulesNotFound(Exception):
    """Invariant: ends the run before WRITE."""


def law_parts(pages: List[GoverningLawPage]) -> List[LawPart]:
    """Invariant: a kind's marked parts come first; section ids are unique across every part."""
    parts: List[LawPart] = []
    numbered = 0
    for _kind, kind_pages in pages_by_kind(pages):
        marked_first = sorted(kind_pages, key=lambda page: page.form_of_government is not True)
        for page in marked_first:
            sections = [
                section.model_copy(update={"id": f"{SECTION_PREFIX}{numbered + index + 1:04d}"})
                for index, section in enumerate(split_sections([page]))
            ]
            numbered += len(sections)
            parts.append(LawPart(id=f"{PART_PREFIX}{len(parts) + 1:02d}", page=page, sections=sections))
    return parts


def law_index(parts: List[LawPart]) -> str:
    lines: List[str] = []
    for part in parts:
        mark = f" ({MARKED})" if part.page.form_of_government else ""
        title = LAW_KIND_TITLES[part.page.kind].removeprefix("# ")
        first = part.sections[0].heading if part.sections else ""
        lines.append(
            f"{part.id} {title}{mark}: {part.page.source_url}, {len(part.sections)} sections, "
            f"{len(part.page.text):,} chars, first: {first}"
        )
    return "\n".join(lines)


def run_tool(action: FindRulesAction, parts: List[LawPart]) -> str:
    if action.action == Action.SEARCH:
        return _search(action.words, parts)
    if action.action == Action.HEADINGS:
        answers = [_headings(given.strip(), parts) for given in action.ids]
    elif action.action == Action.READ:
        answers = [_read(given.strip(), parts) for given in action.ids]
    else:
        return ""
    if not answers:
        return "Name at least one id."
    return "\n\n".join(f"{given}:\n{answer}" for given, answer in zip(action.ids, answers))


def _headings(part_id: str, parts: List[LawPart]) -> str:
    for part in parts:
        if part.id == part_id:
            return _capped(heading_listing(part.sections))
    return _unknown(part_id)


def _search(words: str, parts: List[LawPart]) -> str:
    phrase = " ".join(words.lower().split())
    if not phrase:
        return "Search for a few words."
    hits: List[str] = []
    for part in parts:
        for section in part.sections:
            flat = " ".join(section.text.split())
            at = _found_at(flat.lower(), phrase)
            if at >= 0:
                hits.append(f"{section.id} ({part.id}, {section.heading}): {_snippet(flat, at)}")
    if not hits:
        return f"No section holds {words!r}."
    shown = hits[:MAX_SEARCH_HITS]
    more = f"\n{len(hits) - len(shown)} more: search for more words to narrow it." if len(hits) > len(shown) else ""
    return _capped("\n".join(shown)) + more


def _found_at(text: str, phrase: str) -> int:
    at = text.find(phrase)
    if at >= 0:
        return at
    words = phrase.split()
    for word in words:
        if word not in text:
            return -1
    return text.find(words[0])


def _snippet(text: str, at: int) -> str:
    start = max(at - SNIPPET_CHARS // 2, 0)
    return text[start:start + SNIPPET_CHARS]


def _read(read_id: str, parts: List[LawPart]) -> str:
    for part in parts:
        if part.id == read_id:
            return _capped(part.page.text)
        for section in part.sections:
            if section.id == read_id:
                return _capped(section.text)
    return _unknown(read_id)


def _unknown(given: str) -> str:
    return f"No part or section {given!r}: ids look like {PART_PREFIX}03 and {SECTION_PREFIX}0017."


def _capped(text: str) -> str:
    if len(text) <= MAX_RESULT_CHARS:
        return text
    return text[:MAX_RESULT_CHARS] + CUT


def chosen_passages(parts: List[LawPart], ids: List[str]) -> List[tuple[LawPart, str]]:
    """Invariant: in the parts' order; a named part is its whole text; unknown ids are dropped."""
    wanted = set(named.strip() for named in ids)
    chosen: List[tuple[LawPart, str]] = []
    for part in parts:
        if part.id in wanted:
            chosen.append((part, part.page.text))
            continue
        sections = [section.text for section in part.sections if section.id in wanted]
        if sections:
            chosen.append((part, "\n".join(sections)))
    return chosen


def chosen_text(chosen: List[tuple[LawPart, str]]) -> str:
    blocks: List[str] = []
    title = None
    for part, text in chosen:
        part_title = LAW_KIND_TITLES[part.page.kind]
        if part_title != title:
            title = part_title
            blocks.append(title)
        blocks.append(text)
    return "\n\n".join(blocks)


def transcript(index: str, question: str, turns: List[Turn]) -> str:
    lines = [f"Parts:\n{index}", question.strip()]
    for number, turn in enumerate(turns, start=1):
        lines.append(f"Action {number}: {turn.action.action.value} {_arguments(turn.action)}\n{turn.result}")
    lines.append(f"{MAX_TOOL_CALLS - len(turns)} actions left. Your next action:")
    return "\n\n".join(lines)


def _arguments(action: FindRulesAction) -> str:
    if action.action == Action.SEARCH:
        return action.words
    return " ".join(action.ids)


async def find_rules(
    pipeline_run_id: str,
    jurisdiction_ocdid: str,
    question: str,
    pages: List[GoverningLawPage],
    spent: Callable[[], Decimal],
    cap_usd: Decimal,
    logger: PipelineRunLogger,
) -> str:
    parts = law_parts(pages)
    index = law_index(parts)
    turns: List[Turn] = []
    while len(turns) < MAX_TOOL_CALLS:
        if spent() >= cap_usd:
            raise RulesNotFound(f"cost cap of ${cap_usd} reached after {len(turns)} actions, no rules named")
        response = await open_router_llm.run_prompt(
            pipeline_run_id,
            jurisdiction_ocdid,
            governing_law_prompts.find_rules_prompt(),
            prompt_name=PROMPT_NAME,
            response_schema=FindRulesAction,
            content=transcript(index, question, turns),
        )
        action = FindRulesAction.model_validate(response)
        logger.info(f"find_rules {len(turns) + 1}: {action.action.value} {_arguments(action)}")
        if action.action == Action.DONE:
            return _named_text(parts, action.ids)
        turns = [*turns, Turn(action=action, result=run_tool(action, parts))]
    raise RulesNotFound(f"no rules named after {MAX_TOOL_CALLS} actions")


def _named_text(parts: List[LawPart], ids: List[str]) -> str:
    chosen = chosen_passages(parts, ids)
    if not chosen:
        raise RulesNotFound(f"done named no part or section that exists: {ids}")
    return chosen_text(chosen)
