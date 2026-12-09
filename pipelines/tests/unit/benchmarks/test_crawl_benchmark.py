import pytest
from scripts.crawl_benchmark.score import score
from scripts.crawl_benchmark.strategies import ecode360_chapters, matching, under_path
from scripts.crawl_benchmark.tape import read_tape, read_truth, replaying
from scripts.crawl_benchmark.scenarios import SCENARIOS
from utils.page_links import PageLink

pytestmark = pytest.mark.unit


def _links(*urls: str) -> list[PageLink]:
    return [PageLink(url=url) for url in urls]


def test_pages_below_a_table_of_contents_are_its_parts():
    links = _links(
        "https://kirkwood.example/government/city-charter/preamble",
        "https://kirkwood.example/government/parks",
        "https://other.example/government/city-charter/x",
    )

    assert under_path("https://kirkwood.example/government/city-charter", links) == [
        "https://kirkwood.example/government/city-charter/preamble"
    ]


def test_with_nothing_below_the_pages_beside_it_are_taken_but_not_itself():
    toc = "https://emmitsburg.example/towngov/charter/charter_index.htm"
    links = _links(toc, "https://emmitsburg.example/towngov/charter/charter_article_1.htm", "https://emmitsburg.example/towngov/agenda.htm")

    assert under_path(toc, links) == ["https://emmitsburg.example/towngov/charter/charter_article_1.htm"]


def test_a_pattern_picks_matching_urls_and_a_broken_one_picks_none():
    links = _links("https://vt.example/statutes/chapter/24/001", "https://vt.example/bill/2026")

    assert matching(r"/statutes/chapter/24/\w+$", links) == ["https://vt.example/statutes/chapter/24/001"]
    assert matching("(", links) == []


def test_ecode360_chapters_are_every_chapter_but_reserved_ones_at_any_depth():
    toc = {"children": [{"type": "division", "href": "/1", "children": [
        {"type": "chapter", "title": "General Provisions", "href": "/2", "children": []},
        {"type": "chapter", "title": "(Reserved)", "href": "/3"},
    ]}]}

    assert ecode360_chapters(toc) == ["https://ecode360.com/2"]


def test_a_score_counts_true_parts_found_and_extra_picks_ignoring_trailing_slashes():
    result = score(["https://x.example/a/", "https://x.example/menu"], ["https://x.example/a", "https://x.example/b"])

    assert (result.found, result.true_parts, result.extra, result.recall) == (1, 2, 1, 0.5)


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda scenario: scenario.name)
async def test_every_scenario_has_its_table_of_contents_recorded_and_true_parts_listed(scenario):
    page = await replaying(read_tape(scenario.name))(scenario.table_of_contents)

    assert page is not None and page.body
    assert read_truth(scenario.name)
