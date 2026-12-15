import re
from typing import List
from urllib.parse import urlparse

from pydantic import BaseModel
from semantic_text_splitter import TextSplitter
from .section_formats import SECTION_FORMATS, SectionFormat
from shared.schemas import LawKind

# A page with no known format splits at the law's own headings: `CHAPTER II`, `Section 5.`,
# `§ 101.`, `221.160`. A comma or lower-case word after the number is a wrapped reference.
_OPENING = r"[^\w\n]*"
_NOT_REFERENCE = r"(?!,|[ \t]+[a-z])"
_GROUP_LINE = re.compile(rf"(?m:^{_OPENING}(?i:chapter|article|part|title|subchapter)\s+(?i:[ivxlc\d]+)\b{_NOT_REFERENCE})")
_SECTION_LINE = re.compile(
    rf"(?m:^{_OPENING}(?i:§+|section|sec\.)\s*\d+(?:[-.]\d+)*\b{_NOT_REFERENCE})|(?m:^{_OPENING}\d+(?:\.\d+)+\.?\s+[A-Z])"
    # A markdown heading, as the publisher converters write them, whatever the state's wording.
    r"|(?m:^#{1,6}[ \t]+\S)"
)
# A longer section is cut into parts of this size, each under its own heading.
SECTION_MAX_CHARS = 4_000
# "Chapter I" alone takes its title from the next line.
_BARE_HEADING_CHARS = 16
_HEADING_CHARS = 90
# Text under no recognised heading is listed by its first line, so the pick can still tell it apart.
NO_HEADING = "(no heading)"
_MARKUP = re.compile(r"[*#_`\\]+")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

# The place's own laws first: they govern, and the state's apply where they say nothing.
LAW_KIND_ORDER = (
    LawKind.CHARTER, LawKind.OPTIONAL_PLAN, LawKind.BALLOT_MEASURE, LawKind.CODE, LawKind.STATUTE, LawKind.CONSTITUTION,
)
PLACE_LAW_KINDS = frozenset({LawKind.CHARTER, LawKind.OPTIONAL_PLAN, LawKind.BALLOT_MEASURE, LawKind.CODE})
LAW_KIND_TITLES = {
    LawKind.CHARTER: "# Charter",
    LawKind.OPTIONAL_PLAN: "# Optional plan",
    LawKind.BALLOT_MEASURE: "# Ballot measures",
    LawKind.CODE: "# Code",
    LawKind.STATUTE: "# Statutes",
    LawKind.CONSTITUTION: "# Constitution",
}


class GoverningLawPage(BaseModel):
    # Its `law_versions` row: what a verified quote cites.
    id: str
    source_url: str
    kind: LawKind
    text: str
    # Contract: set only on a statute's part, from its zip manifest.
    form_of_government: bool | None


def pages_by_kind(pages: List[GoverningLawPage]) -> List[tuple[LawKind, List[GoverningLawPage]]]:
    """In `LAW_KIND_ORDER`, each kind's pages in their stored order; a kind with none is left out."""
    grouped: List[tuple[LawKind, List[GoverningLawPage]]] = []
    for kind in LAW_KIND_ORDER:
        kind_pages = [page for page in pages if page.kind == kind]
        if kind_pages:
            grouped.append((kind, kind_pages))
    return grouped


class Section(BaseModel):
    # Shown to the model instead of a number: it answered with the § number when shown a list
    # index, shifting every pick by one.
    id: str
    # The subchapter it sits in, "" before the first.
    group: str
    heading: str
    text: str


def split_sections(pages: List[GoverningLawPage]) -> List[Section]:
    """Every section of every page, numbered across pages: by the publisher's format where it is
    known, else at the law's own headings."""
    sections: List[Section] = []
    for page in pages:
        section_format = SECTION_FORMATS.get(urlparse(page.source_url).hostname or "")
        first_number = len(sections) + 1
        if section_format is None:
            sections.extend(_headed_sections(page.text, first_number))
        else:
            sections.extend(_page_sections(page.text, section_format, first_number))
    return sections


def heading_listing(sections: List[Section]) -> str:
    lines: List[str] = []
    group = None
    for section in sections:
        if section.group != group:
            group = section.group
            if group:
                lines.append(group)
        lines.append(f"  {section.id}: {section.heading}")
    return "\n".join(lines)


def _page_sections(page: str, section_format: SectionFormat, first_number: int) -> List[Section]:
    """A page's text before its first section, the site's header and navigation, belongs to none."""
    found: List[Section] = []
    body: List[str] = []
    group = ""
    for line in page.splitlines():
        group_line = section_format.group.match(line)
        anchor = section_format.anchor.match(line)
        if group_line:
            group = group_line.group(1).strip()
        elif anchor:
            found = _with_body(found, body)
            body = []
            number = first_number + len(found)
            found.append(Section(id=f"H{number:04d}", group=group, heading=anchor.group(1).strip(), text=line))
        elif found:
            body.append(line)
    return _with_body(found, body)


def _headed_sections(page: str, first_number: int) -> List[Section]:
    """Every character lands in a section, so a wrong split can cost a pick but never text."""
    found: List[Section] = []
    group = ""
    starts = _heading_starts(page)
    for start, end in zip(starts, [*starts[1:], len(page)]):
        headed = bool(_SECTION_LINE.match(page, start) or _GROUP_LINE.match(page, start))
        heading = _heading_at(page, start) if headed else ""
        if _GROUP_LINE.match(page, start):
            group = heading
        for part in _parts(page[start:end]):
            label = heading or f"{NO_HEADING} {_preview(part)}"
            found.append(Section(id=f"H{first_number + len(found):04d}", group=group, heading=label, text=part))
    return found


def _preview(part: str) -> str:
    first_line = next((line for line in part.splitlines() if line.strip()), "")
    return _clean_heading(first_line)[:_HEADING_CHARS]


def _heading_starts(page: str) -> List[int]:
    headings = {match.start() for pattern in (_GROUP_LINE, _SECTION_LINE) for match in pattern.finditer(page)}
    return sorted(headings | {0})


def _heading_at(page: str, start: int) -> str:
    lines = page[start:start + 2 * _HEADING_CHARS].split("\n")
    heading = _clean_heading(lines[0])
    if len(heading) < _BARE_HEADING_CHARS and len(lines) > 1:
        heading = f"{heading} {_clean_heading(lines[1])}".strip()
    return heading[:_HEADING_CHARS]


def _clean_heading(line: str) -> str:
    return " ".join(_MARKUP.sub("", _LINK.sub(r"\1", line)).split()).strip(" -")


def _parts(text: str) -> List[str]:
    if len(text) <= SECTION_MAX_CHARS:
        return [text]
    return TextSplitter(SECTION_MAX_CHARS, trim=False).chunks(text)


def _with_body(found: List[Section], body: List[str]) -> List[Section]:
    if not found or not body:
        return found
    last = found[-1]
    return [*found[:-1], last.model_copy(update={"text": "\n".join([last.text, *body])})]
