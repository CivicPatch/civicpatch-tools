"""Which links are a law's parts on a site without its own rule, checked against the benchmark's recorded tables of contents and the parts a person
listed for each (`tests/unit/fixtures/crawl_benchmark`)."""

from typing import List

import pytest
from runners.pipeline01_governing_law_collector import parts
from runners.pipeline01_governing_law_collector.pick import law_name
from scripts.crawl_benchmark.tape import as_page, read_tape, read_truth
from shared.schemas import LawKind, SavedLaw
from utils.page_links import PageLink, page_links

pytestmark = pytest.mark.unit

_TOWN = "ocd-jurisdiction/country:us/state:vt/place:stowe/government"


def _recorded_links(scenario: str, url: str) -> List[PageLink]:
    page = as_page(read_tape(scenario)[url])
    return page_links(page.body, page.url)


@pytest.mark.parametrize(
    "scenario,table_of_contents",
    [
        ("kirkwood_charter", "https://www.kirkwoodmo.org/government/city-charter"),
        ("emmitsburg_charter", "https://emmitsburg.net/towngov/charter/charter_index.htm"),
    ],
)
def test_on_a_places_own_site_the_pages_below_or_beside_are_the_parts(scenario: str, table_of_contents: str):
    found = [link.url for link in parts.under_path(table_of_contents, _recorded_links(scenario, table_of_contents))]

    for part in read_truth(scenario):
        assert part in found


def test_beside_a_page_at_the_sites_root_is_not_the_whole_site():
    links = [PageLink(url="https://stowe.gov/news/1"), PageLink(url="https://stowe.gov/charter/article-1")]

    assert parts.under_path("https://stowe.gov/charter", links) == [PageLink(url="https://stowe.gov/charter/article-1")]
    assert parts.under_path("https://stowe.gov/town-charter", links) == []



def test_the_model_names_links_by_id_and_an_unknown_id_is_dropped():
    links = [PageLink(url="https://x.gov/a", text="Article 1"), PageLink(url="https://x.gov/b", text="Article 2")]

    assert parts.link_lines(links) == "L0000\thttps://x.gov/a\tArticle 1\nL0001\thttps://x.gov/b\tArticle 2"
    assert parts.links_named(["L0001", "L0001", "L0009"], links) == [links[1]]


def test_the_first_link_to_a_url_keeps_its_place_and_its_text():
    links = [
        PageLink(url="https://x.gov/b", text="Article 2"),
        PageLink(url="https://x.gov/a", text="Article 1"),
        PageLink(url="https://x.gov/b", text="Read more"),
    ]

    assert parts.one_per_url(links) == links[:2]


@pytest.mark.parametrize("text,name", [("  Article 1 ", "Article 1"), ("", None), ("   ", None)])
def test_a_part_is_named_by_its_links_text_and_a_link_without_text_leaves_it_untitled(text: str, name: str | None):
    assert parts.part_name(PageLink(url="https://x.gov/a", text=text)) == name


def test_a_law_is_named_by_its_name_else_its_kind_and_whose_it_is():
    named = SavedLaw(id="1", jurisdiction_ocdid=_TOWN, kind=LawKind.CHARTER, url="https://x.gov/c", name="Stowe Town Charter")
    own = SavedLaw(id="2", jurisdiction_ocdid=_TOWN, kind=LawKind.CODE, url="https://x.gov/code")
    state = SavedLaw(id="3", jurisdiction_ocdid="ocd-jurisdiction/country:us/state:vt/government", kind=LawKind.STATUTE, url="https://vt.gov/s")

    assert [law_name(law, "Stowe town", _TOWN) for law in (named, own, state)] == [
        "Stowe Town Charter",
        "the code of ordinances of Stowe town",
        "the statutes of the state",
    ]
