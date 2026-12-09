"""Which links are a law's parts, checked against the benchmark's recorded tables of contents and the parts a person
listed for each (`tests/unit/fixtures/crawl_benchmark`)."""

import json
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
        ("amlegal_sf_charter", "https://codelibrary.amlegal.com/codes/san_francisco/latest/sf_charter/0-0-0-1"),
        ("ca_constitution", "https://leginfo.legislature.ca.gov/faces/codesTOCSelected.xhtml?tocCode=CONS"),
    ],
)
def test_a_publishers_rule_finds_every_part_a_person_listed(scenario: str, table_of_contents: str):
    adapter = parts.link_adapter(table_of_contents)
    assert adapter is not None

    found = adapter(table_of_contents, _recorded_links(scenario, table_of_contents))

    for part in read_truth(scenario):
        assert part in found


def test_a_vermont_title_is_read_as_each_chapters_full_text():
    toc = "https://legislature.vermont.gov/statutes/title/24"

    found = parts.vermont_parts(toc, _recorded_links("vt_statutes_title_24", toc))

    chapters = [part.replace("/statutes/chapter/", "/statutes/fullchapter/") for part in read_truth("vt_statutes_title_24")]
    assert sorted(found) == sorted(chapters)


def test_an_ecode360_code_is_read_as_each_chapters_print_page():
    code = parts.ecode360_code("https://ecode360.com/HO0741")
    assert code == "HO0741"
    toc = json.loads(as_page(read_tape("ecode360_town_code")[parts.ecode360_toc_url(code)]).body)

    found = parts.ecode360_parts(code, toc)

    guids = [part.rsplit("/", 1)[1] for part in read_truth("ecode360_town_code")]
    assert found == [f"https://ecode360.com/print/HO0741?guid={guid}" for guid in guids]


@pytest.mark.parametrize(
    "scenario,table_of_contents",
    [
        ("kirkwood_charter", "https://www.kirkwoodmo.org/government/city-charter"),
        ("emmitsburg_charter", "https://emmitsburg.net/towngov/charter/charter_index.htm"),
    ],
)
def test_on_a_places_own_site_the_pages_below_or_beside_are_the_parts(scenario: str, table_of_contents: str):
    found = parts.under_path(table_of_contents, _recorded_links(scenario, table_of_contents))

    for part in read_truth(scenario):
        assert part in found


def test_beside_a_page_at_the_sites_root_is_not_the_whole_site():
    links = [PageLink(url="https://stowe.gov/news/1"), PageLink(url="https://stowe.gov/charter/article-1")]

    assert parts.under_path("https://stowe.gov/charter", links) == ["https://stowe.gov/charter/article-1"]
    assert parts.under_path("https://stowe.gov/town-charter", links) == []


def test_off_a_known_host_there_is_no_fixed_rule():
    assert parts.link_adapter("https://stowe.gov/charter") is None
    assert parts.ecode360_code("https://stowe.gov/charter") is None


def test_the_model_names_links_by_id_and_an_unknown_id_is_dropped():
    links = [PageLink(url="https://x.gov/a", text="Article 1"), PageLink(url="https://x.gov/b", text="Article 2")]

    assert parts.link_lines(links) == "L0000\thttps://x.gov/a\tArticle 1\nL0001\thttps://x.gov/b\tArticle 2"
    assert parts.links_named(["L0001", "L0001", "L0009"], links) == ["https://x.gov/b"]


def test_a_pick_of_more_than_half_the_links_shown_is_a_runaway():
    assert (parts.is_runaway_pick(2, 4), parts.is_runaway_pick(3, 4), parts.is_runaway_pick(0, 0)) == (False, True, False)


def test_a_law_is_named_by_its_name_else_its_kind_and_whose_it_is():
    named = SavedLaw(id="1", jurisdiction_ocdid=_TOWN, kind=LawKind.CHARTER, url="https://x.gov/c", name="Stowe Town Charter")
    own = SavedLaw(id="2", jurisdiction_ocdid=_TOWN, kind=LawKind.CODE, url="https://x.gov/code")
    state = SavedLaw(id="3", jurisdiction_ocdid="ocd-jurisdiction/country:us/state:vt/government", kind=LawKind.STATUTE, url="https://vt.gov/s")

    assert [law_name(law, "Stowe town", _TOWN) for law in (named, own, state)] == [
        "Stowe Town Charter",
        "the code of ordinances of Stowe town",
        "the statutes of the state",
    ]
