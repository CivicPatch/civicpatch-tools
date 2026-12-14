"""Each law site's own rule, run through `site_of` on the benchmark's recorded pages and checked against the parts a
person listed for each (`tests/unit/fixtures/crawl_benchmark`)."""

import re

import pytest
from runners.pipeline01_governing_law_collector import law_sites
from runners.pipeline01_governing_law_collector.law_sites import LawSite, NotContents, Parts, WholeLaw, reader_of
from runners.pipeline01_governing_law_collector.law_sites.publishers import ecode360
from converters.page import FetchedPage
from scripts.crawl_benchmark.tape import as_page, read_tape, read_truth
from utils.page_links import PageLink

pytestmark = pytest.mark.unit


def _site(url: str) -> LawSite:
    site = law_sites.site_of(url)
    assert site is not None
    return site


def _answer(scenario: str, url: str) -> law_sites.Answer:
    site = _site(url)
    return site.answer(url, as_page(read_tape(scenario)[site.contents_url(url)]))


@pytest.mark.parametrize(
    "scenario,table_of_contents",
    [
        ("amlegal_sf_charter", "https://codelibrary.amlegal.com/codes/san_francisco/latest/sf_charter/0-0-0-1"),
        ("ca_constitution", "https://leginfo.legislature.ca.gov/faces/codesTOCSelected.xhtml?tocCode=CONS"),
    ],
)
def test_a_sites_rule_finds_every_part_a_person_listed(scenario: str, table_of_contents: str):
    answer = _answer(scenario, table_of_contents)

    assert isinstance(answer, Parts)
    urls = [link.url for link in answer.links]
    for part in read_truth(scenario):
        assert part in urls


def test_a_vermont_title_is_read_as_each_chapters_full_text():
    answer = _answer("vt_statutes_title_24", "https://legislature.vermont.gov/statutes/title/24")

    chapters = [part.replace("/statutes/chapter/", "/statutes/fullchapter/") for part in read_truth("vt_statutes_title_24")]
    assert isinstance(answer, Parts)
    assert sorted(link.url for link in answer.links) == sorted(chapters)
    assert all(link.text for link in answer.links)


def test_an_ecode360_code_is_read_from_its_json_contents_as_each_chapters_print_page():
    url = "https://ecode360.com/HO0741"
    assert _site(url).contents_url(url) == "https://ecode360.com/toc/HO0741"

    answer = _answer("ecode360_town_code", url)

    guids = [part.rsplit("/", 1)[1] for part in read_truth("ecode360_town_code")]
    assert isinstance(answer, Parts)
    assert [link.url for link in answer.links] == [f"https://ecode360.com/print/HO0741?guid={guid}" for guid in guids]
    assert all(link.text for link in answer.links)


def test_a_vermont_full_chapter_is_the_whole_law():
    url = "https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/003"
    page = FetchedPage(url=url, content_type="text/html", body=b"<html><body>Charter</body></html>", by_browser=False)

    assert _site(url).answer(url, page) == WholeLaw()


def test_off_a_known_site_there_is_no_rule():
    assert law_sites.site_of("https://stowe.gov/charter") is None


def _page(url: str, body: bytes) -> FetchedPage:
    return FetchedPage(url=url, content_type="text/html", body=body, by_browser=False)


def test_an_american_legal_overview_is_no_laws_table_of_contents():
    url = "https://codelibrary.amlegal.com/codes/awendawsc/latest/overview"

    assert isinstance(_site(url).answer(url, _page(url, b"<html><body>Codes</body></html>")), NotContents)


def test_an_ecode360_code_listing_no_chapters_is_no_laws_table_of_contents():
    url = "https://ecode360.com/ST1234"

    assert isinstance(_site(url).answer(url, _page(_site(url).contents_url(url), b'{"children": []}')), NotContents)


def test_an_ecode360_url_naming_no_code_is_answered_from_the_page_itself():
    url = "https://ecode360.com/"
    site = _site(url)

    assert site.contents_url(url) == url
    assert isinstance(site.answer(url, _page(url, b"<html></html>")), NotContents)


@pytest.mark.parametrize("url", ["https://codelibrary.amlegal.com/codes/x/latest/overview/", "https://codelibrary.amlegal.com/codes/x"])
def test_an_american_legal_page_outside_any_code_is_no_laws_table_of_contents_with_or_without_a_slash(url: str):
    assert isinstance(_site(url).answer(url, _page(url, b"<html></html>")), NotContents)


def test_an_american_legal_code_without_a_trailing_slash_lists_its_documents():
    url = "https://codelibrary.amlegal.com/codes/x/latest/x_code"
    body = b'<html><body><a href="/codes/x/latest/x_code/0-0-0-2">Chapter 1</a></body></html>'

    assert _site(url).answer(url, _page(url, body)) == Parts(
        links=(PageLink(url="https://codelibrary.amlegal.com/codes/x/latest/x_code/0-0-0-2", text="Chapter 1"),)
    )


def test_an_ecode360_listing_that_is_not_its_json_contents_raises_a_value_error():
    url = "https://ecode360.com/ST1234"

    with pytest.raises(ValueError):
        _site(url).answer(url, _page(_site(url).contents_url(url), b"[]"))


def test_an_ecode360_chapter_without_a_guid_is_not_a_part():
    url = "https://ecode360.com/ST1234"
    toc = b'{"children": [{"type": "chapter", "title": "Chapter 1"}, {"type": "chapter", "title": "Chapter 2", "guid": "9"}]}'

    assert _site(url).answer(url, _page(_site(url).contents_url(url), toc)) == Parts(
        links=(PageLink(url="https://ecode360.com/print/ST1234?guid=9", text="Chapter 2"),)
    )


def test_an_ecode360_chapter_listed_twice_is_one_part():
    url = "https://ecode360.com/ST1234"
    toc = b'{"children": [{"type": "chapter", "title": "Chapter 2", "guid": "9", "children": [{"type": "chapter", "title": "Chapter 2", "guid": "9"}]}]}'

    assert _site(url).answer(url, _page(_site(url).contents_url(url), toc)) == Parts(
        links=(PageLink(url="https://ecode360.com/print/ST1234?guid=9", text="Chapter 2"),)
    )


def test_an_ecode360_print_page_is_read_by_that_sites_reader_and_other_pages_by_their_format():
    assert reader_of("https://ecode360.com/print/HO0741?guid=1") is ecode360.PRINT_PAGE_READER
    assert reader_of("https://ecode360.com/HO0741") is None
    assert reader_of("https://example.gov/print/charter") is None


def test_a_heading_whose_title_is_on_the_next_line_keeps_it():
    markdown = "## \n                [Chapter 1. General Provisions](#8728142)\n              \n\n#### \n  § 1-1. Citation.\n"

    assert ecode360.joined_headings(markdown) == "## [Chapter 1. General Provisions](#8728142)\n              \n\n#### § 1-1. Citation.\n"


def test_a_heading_with_its_title_on_its_line_and_a_lone_marker_before_a_blank_line_stay_as_they_are():
    markdown = "## Article I\n\nText.\n\n##\n\nMore."

    assert ecode360.joined_headings(markdown) == markdown


def test_an_ecode360_print_pages_headings_keep_their_titles():
    body = (
        "<html><body><div id='content'><h2>\n  <a href='#1'>Chapter 1. General Provisions</a>\n</h2><p>"
        + "The ordinances embraced in the following chapters shall constitute the Code. " * 8
        + "</p><h4>\n  <a href='#2'>§ 1-1. Citation of Code.</a>\n</h4><p>"
        + "The Code may be cited as the Nashua Revised Ordinances. " * 8
        + "</p></div></body></html>"
    ).encode()
    markdown = ecode360.PRINT_PAGE_READER.to_markdown(body)

    assert re.search(r"^## \[?Chapter 1\. General Provisions", markdown, re.MULTILINE)
    assert re.search(r"^#### \[?§ 1-1\. Citation of Code\.", markdown, re.MULTILINE)


def test_an_ecode360_print_page_saved_as_a_law_is_the_whole_law_read_from_itself():
    url = "https://ecode360.com/print/DO0878?guid=32591433"

    assert _site(url).contents_url(url) == url
    assert _site(url).answer(url, _page(url, b"<html><body>Charter</body></html>")) == WholeLaw()
