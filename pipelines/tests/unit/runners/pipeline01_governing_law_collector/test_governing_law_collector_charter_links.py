import pytest
from pydantic import ValidationError

from runners.pipeline01_governing_law_collector.charter_links import (
    CHARTER_LINKS_DIR,
    CHARTER_LINKS_FILES,
    CharterLinkList,
    CharterLinks,
    charter_links_path,
    parse_charter_links,
    read_charter_links,
)

pytestmark = pytest.mark.unit

STOWE = "ocd-jurisdiction/country:us/state:vt/place:stowe/government"


def test_a_charter_index_title_names_the_place():
    with pytest.raises(ValidationError, match="has no {place}"):
        CharterLinkList(url="https://example.gov/charters", title="{lsad} charter")


def test_a_file_with_no_list_publishes_none():
    assert parse_charter_links("") == CharterLinks()


def test_a_place_and_a_county_read_their_own_levels_file():
    assert charter_links_path(STOWE).parts[-2:] == ("vt", "local.yml")
    assert charter_links_path("ocd-jurisdiction/country:us/state:vt/county:lamoille/government").parts[-2:] == ("vt", "counties.yml")


def test_vermonts_file_is_the_title_24_appendix():
    charter_link_list = read_charter_links(STOWE).charter_link_list
    assert charter_link_list is not None
    assert charter_link_list.url == "https://legislature.vermont.gov/statutes/title/24APPENDIX"


def test_a_state_with_no_file_publishes_no_list():
    assert read_charter_links("ocd-jurisdiction/country:us/state:wy/place:casper/government") == CharterLinks()


def test_a_jurisdiction_is_listed_by_its_ocdid():
    with pytest.raises(ValidationError):
        parse_charter_links("jurisdictions:\n  Oregon City: https://library.municode.com/or/oregon_city\n")


def test_every_file_parses():
    for path in sorted(CHARTER_LINKS_DIR.glob(CHARTER_LINKS_FILES)):
        parse_charter_links(path.read_text())
