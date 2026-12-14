import re
from datetime import datetime
from urllib.parse import urlparse

from schemas.law_pages import LawPage, PageLink, RailEntry, RenderedText
from shared.schemas import LawKind, LawVersion, SavedLaw
from shared.utils.url_utils import is_web_url

# Contract: mirrors LAW_KIND_LABEL in frontend/schemas/governing-law.ts.
KIND_LABEL = {
    LawKind.CONSTITUTION: "Constitution",
    LawKind.STATUTE: "Statute",
    LawKind.CHARTER: "Charter",
    LawKind.CODE: "Code library",
    LawKind.OPTIONAL_PLAN: "Optional plan",
    LawKind.BALLOT_MEASURE: "Ballot measures",
}
HOME = PageLink(label="home", href="/")
LAWS_ANCHOR = "#laws"
_MARKDOWN_LINK = re.compile(
    r"""
    (?<!!)              # not an image: ![alt](src)
    \[ ([^\]]*) \]      # the link's words
    \( ([^)]*) \)        # its target
    """,
    re.VERBOSE,
)


def law_title(law: SavedLaw) -> str:
    return law.name or KIND_LABEL[law.kind]


def part_title(part: SavedLaw) -> str:
    return part.name or f"Part {part.sort_order}"


def part_count(count: int) -> str:
    if count == 1:
        return "1 part"
    return f"{count} parts"


def law_href(law_id: str) -> str:
    return f"/laws/{law_id}"


def part_href(law_id: str, part_id: str) -> str:
    return f"/laws/{law_id}/parts/{part_id}"


def unlinked(markdown: str) -> str:
    return _MARKDOWN_LINK.sub(_words_unless_web_link, markdown)


def _words_unless_web_link(link: re.Match[str]) -> str:
    if is_web_url(link.group(2)):
        return link.group(0)
    return link.group(1)


def read_on(version: LawVersion | None) -> str:
    if version is None:
        return "not read yet"
    return f"read {_day(version.last_checked_at)}"


def neighbours(parts: list[SavedLaw], part_id: str) -> tuple[SavedLaw | None, SavedLaw | None]:
    ids = [part.id for part in parts]
    at = ids.index(part_id)
    previous = parts[at - 1] if at > 0 else None
    following = parts[at + 1] if at + 1 < len(parts) else None
    return previous, following


def law_page(law: SavedLaw, place: PageLink, parts: list[SavedLaw], version: LawVersion | None, text: RenderedText | None) -> LawPage:
    title = law_title(law)
    meta = f"{place.label}, {part_count(len(parts))}" if parts else f"{place.label}, {read_on(version)}"
    source = _site(law.url) if parts else _source(version)
    return LawPage(
        title=title,
        breadcrumb=[HOME, _laws_of(place), PageLink(label=title, href=law_href(law.id))],
        meta=meta,
        source=source,
        contents=[_part_link(law, part) for part in parts],
        parts=[],
        text=text,
        previous=None,
        next=None,
    )


def part_page(
    law: SavedLaw, place: PageLink, parts: list[SavedLaw], part: SavedLaw, version: LawVersion | None, text: RenderedText | None
) -> LawPage:
    title = part_title(part)
    previous, following = neighbours(parts, part.id)
    return LawPage(
        title=title,
        breadcrumb=[HOME, _laws_of(place), PageLink(label=law_title(law), href=law_href(law.id)), PageLink(label=title, href=part_href(law.id, part.id))],
        meta=f"{law_title(law)}, part {part.sort_order} of {len(parts)}, {read_on(version)}",
        source=_source(version),
        contents=[],
        parts=[RailEntry(link=_part_link(law, each), current=each.id == part.id) for each in parts],
        text=text,
        previous=_part_link(law, previous) if previous else None,
        next=_part_link(law, following) if following else None,
    )


def _laws_of(place: PageLink) -> PageLink:
    return PageLink(label=place.label, href=f"{place.href}{LAWS_ANCHOR}")


def _part_link(law: SavedLaw, part: SavedLaw) -> PageLink:
    return PageLink(label=part_title(part), href=part_href(law.id, part.id))


def _source(version: LawVersion | None) -> PageLink | None:
    if version is None:
        return None
    return _site(version.source_url)


def _site(url: str) -> PageLink:
    return PageLink(label=urlparse(url).netloc.removeprefix("www."), href=url)


def _day(moment: datetime) -> str:
    return f"{moment.day} {moment:%b %Y}".lower()
