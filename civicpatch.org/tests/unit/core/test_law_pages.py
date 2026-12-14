from datetime import datetime, timezone

import pytest
from core.law_pages import law_page, law_title, neighbours, part_count, part_page, part_title, unlinked
from schemas.law_pages import PageLink, RenderedText
from shared.schemas import LawKind, LawVersion, SavedLaw

pytestmark = pytest.mark.unit

_PLACE = PageLink(label="Nashua", href="/ocd-jurisdiction/country:us/state:nh/place:nashua/government")
_CODE = SavedLaw(id="law-1", jurisdiction_ocdid="ocd-x", kind=LawKind.CODE, url="https://ecode360.com/NA2698", added_by_user_id="u1")
_TEXT = RenderedText(body_html="<p>§ 1-1.</p>", toc_html="")


def _part(n: int, name: str | None = None) -> SavedLaw:
    return _CODE.model_copy(update={"id": f"part-{n}", "name": name, "sort_order": n, "part_of_law_id": _CODE.id})


def _version(law_id: str) -> LawVersion:
    read = datetime(2026, 12, 10, 19, 47, tzinfo=timezone.utc)
    return LawVersion(
        id="v1", law_id=law_id, kind=LawKind.CODE, source_url="https://www.ecode360.com/print/NA2698?guid=1",
        text_blob_id="b1", file_blob_id=None, first_seen_at=read, last_checked_at=read, pipeline_run_id="r1",
        uploaded_by_user_id=None,
    )


def test_a_law_is_titled_by_its_name_else_its_kind_and_a_part_by_its_name_else_its_place():
    assert law_title(_CODE) == "Code library"
    assert law_title(_CODE.model_copy(update={"name": "Nashua Revised Ordinances"})) == "Nashua Revised Ordinances"
    assert part_title(_part(3)) == "Part 3"
    assert part_title(_part(1, "Chapter 1. General Provisions")) == "Chapter 1. General Provisions"


def test_one_part_is_singular_and_more_are_plural():
    assert part_count(1) == "1 part"
    assert part_count(53) == "53 parts"


def test_a_link_into_the_publishers_own_page_keeps_only_its_words():
    markdown = "## [Chapter 1](#8728142)\n\n[A.](8728146#8728146) See [the state](https://nh.gov/rsa) ![seal](seal.png)"

    assert unlinked(markdown) == "## Chapter 1\n\nA. See [the state](https://nh.gov/rsa) ![seal](seal.png)"


def test_a_part_has_neighbours_but_at_either_end():
    parts = [_part(1), _part(2), _part(3)]

    assert neighbours(parts, "part-2") == (parts[0], parts[2])
    assert neighbours(parts, "part-1") == (None, parts[1])
    assert neighbours(parts, "part-3") == (parts[1], None)


def test_a_law_with_parts_is_its_table_of_contents():
    page = law_page(_CODE, _PLACE, [_part(1, "Chapter 1"), _part(2)], None, None)

    assert [(link.label, link.href) for link in page.contents] == [("Chapter 1", "/laws/law-1/parts/part-1"), ("Part 2", "/laws/law-1/parts/part-2")]
    assert page.parts == [] and page.text is None
    assert page.meta == "Nashua, 2 parts"
    assert page.source == PageLink(label="ecode360.com", href=_CODE.url)
    assert [crumb.href for crumb in page.breadcrumb] == ["/", f"{_PLACE.href}#laws", "/laws/law-1"]


def test_a_whole_law_is_its_text_with_where_it_was_read():
    page = law_page(_CODE, _PLACE, [], _version(_CODE.id), _TEXT)

    assert page.text == _TEXT and page.contents == []
    assert page.meta == "Nashua, read 10 dec 2026"
    assert page.source == PageLink(label="ecode360.com", href="https://www.ecode360.com/print/NA2698?guid=1")


def test_a_parts_page_lists_every_part_beside_it_and_links_its_neighbours():
    parts = [_part(1, "Chapter 1"), _part(2, "Chapter 5"), _part(3)]

    page = part_page(_CODE, _PLACE, parts, parts[1], _version("part-2"), _TEXT)

    assert page.title == "Chapter 5"
    assert [(entry.link.label, entry.current) for entry in page.parts] == [("Chapter 1", False), ("Chapter 5", True), ("Part 3", False)]
    assert (page.previous.label, page.next.label) == ("Chapter 1", "Part 3")
    assert page.meta == "Code library, part 2 of 3, read 10 dec 2026"
    assert [crumb.label for crumb in page.breadcrumb] == ["home", "Nashua", "Code library", "Chapter 5"]
