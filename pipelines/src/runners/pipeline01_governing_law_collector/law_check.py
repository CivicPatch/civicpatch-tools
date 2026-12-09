"""Whether a table of contents is the law it was saved as: a free filter, then Jev names the document. Measured
against blind labels (`plans/scripts/logs/jev-accuracy/score.txt`), it rejects the drafts, model charters and
cable franchises a count of section markers let through."""

import re
from typing import Any, Dict, List

from services.open_router import decisions
from shared.schemas import LawKind

MIN_CHARS = 1_000
# Confidence moves by up to 0.07 on a repeat, and a real page lost here cannot be recovered later.
MIN_CONFIDENCE = 0.6
PROMPT_NAME = "law_page_check"
OPENING_CHARS = 3_000
MAX_HEADINGS = 40
HEADING_CHARS = 120
LABEL_CHARTER = "charter"
LABEL_AMENDMENT = "amendment"
LABEL_CODE = "code"
LABEL_STATUTE = "statute"
LABEL_CONSTITUTION = "constitution"
# A plan's adoption or a measure is a vote's record, which no label names: the person who saved it is trusted.
KEPT_LABELS: Dict[LawKind, List[str]] = {
    LawKind.CHARTER: [LABEL_CHARTER, LABEL_AMENDMENT],
    LawKind.CODE: [LABEL_CODE],
    LawKind.STATUTE: [LABEL_STATUTE],
    LawKind.CONSTITUTION: [LABEL_CONSTITUTION],
}
_LAW_WORDS = re.compile(r"\b(charter|statutes?|constitution|ordinances?|municipal code|county code|revised code)\b", re.IGNORECASE)
_HEADING = re.compile(r"^(#{1,6} |\*\*|- \*\*|(section|article|chapter|sec\.)\s|§)", re.IGNORECASE)
_CRITERIA = {
    LABEL_CHARTER: "The place's own charter or home rule charter, in force, in whole or in part, or its contents.",
    LABEL_AMENDMENT: "An adopted amendment to the place's charter, published on its own.",
    "proposed": "A draft, ballot notice, review committee paper or proposal about a charter, not adopted law.",
    "other_place": "A charter or law of some other place.",
    LABEL_CODE: "A municipal or county code of ordinances, or its contents.",
    LABEL_STATUTE: "A state's statutes or a title or chapter of them, or their contents.",
    LABEL_CONSTITUTION: "A state constitution, or its contents.",
    "news": "News, minutes, agendas, or a page that merely mentions a law.",
    "other": "Anything else.",
}


def is_checked(kind: LawKind) -> bool:
    return kind in KEPT_LABELS


def might_be_law(markdown: str) -> bool:
    return len(markdown) >= MIN_CHARS and _LAW_WORDS.search(markdown) is not None


def headings(markdown: str) -> List[str]:
    lines = (line.strip() for line in markdown.splitlines())
    return [line[:HEADING_CHARS] for line in lines if _HEADING.match(line)][:MAX_HEADINGS]


def document_state(markdown: str, url: str, name: str) -> Dict[str, Any]:
    return {"place": name, "url": url, "characters": len(markdown), "opening": markdown[:OPENING_CHARS], "headings": headings(markdown)}


async def is_the_law(kind: LawKind, markdown: str, url: str, name: str, pipeline_run_id: str, jurisdiction_ocdid: str) -> bool:
    if not is_checked(kind):
        return True
    if not might_be_law(markdown):
        return False
    instructions = f"What is this document, as it concerns {name}?"
    answer = await decisions.choose(pipeline_run_id, jurisdiction_ocdid, PROMPT_NAME, url, document_state(markdown, url, name), instructions, _CRITERIA)
    return answer.choice in KEPT_LABELS[kind] and (answer.confidence or 0) >= MIN_CONFIDENCE
