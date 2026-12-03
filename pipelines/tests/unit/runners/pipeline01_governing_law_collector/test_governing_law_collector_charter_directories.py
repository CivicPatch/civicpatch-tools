import pytest

from runners.pipeline01_governing_law_collector.charter_directories import DirectoryEntry, Jurisdiction, matched, with_jurisdictions
from runners.pipeline01_governing_law_collector.charter_publishers import ICC_TITLES, MUNICODE_TITLES, icc_entries

pytestmark = pytest.mark.unit

ALBANY = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/place:albany/government", name="Albany city")
OREGON_CITY = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/place:oregon_city/government", name="Oregon City city")
CLATSOP = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/county:clatsop/government", name="Clatsop County")
DIRECTORY = """
<div class="state OR"><a class="codeLink" href="https://ecode360.com/AL4334">City of Albany</a>
  <a class="codeLink" href="https://clatsopcounty.municipal.codes">Clatsop County</a></div>
<div class="state NY"><a class="codeLink" href="https://ecode360.com/AL0001">City of Albany</a></div>
"""


def _entry(name: str, url: str) -> DirectoryEntry:
    return DirectoryEntry(name=name, url=url, titles=ICC_TITLES)


def test_a_bare_name_matches_a_jurisdiction():
    bare = DirectoryEntry(name="Oregon City", url="https://library.municode.com/or/oregon_city", titles=MUNICODE_TITLES)

    assert matched([bare], [ALBANY, OREGON_CITY]).listed == {OREGON_CITY.id: bare.url}


def test_a_city_and_a_county_each_match_their_own_title():
    matches = matched(icc_entries(DIRECTORY, "or"), [ALBANY, CLATSOP])

    assert matches.listed == {ALBANY.id: "https://ecode360.com/AL4334", CLATSOP.id: "https://clatsopcounty.municipal.codes"}
    assert (matches.unmatched, matches.ambiguous, matches.listed_twice) == ((), (), ())


def test_an_entry_naming_no_jurisdiction_is_reported():
    lost = _entry("City of Dunes City", "https://ecode360.com/DU0001")

    assert matched([lost], [ALBANY]).unmatched == (lost,)


def test_an_entry_naming_several_jurisdictions_is_left_out():
    albany_town = Jurisdiction(id="ocd-jurisdiction/country:us/state:or/place:albany_town/government", name="Albany town")
    bare = DirectoryEntry(name="Albany", url="https://library.municode.com/or/albany", titles=("{place}",))

    matches = matched([bare], [ALBANY, albany_town])

    assert matches.listed == {}
    assert matches.ambiguous[0].jurisdiction_ids == (ALBANY.id, albany_town.id)


def test_a_jurisdiction_two_entries_name_is_left_out():
    matches = matched([_entry("City of Albany", "https://ecode360.com/A"), _entry("City of Albany", "https://ecode360.com/B")], [ALBANY])

    assert matches.listed == {}
    assert matches.listed_twice[0].urls == ("https://ecode360.com/A", "https://ecode360.com/B")


def test_the_jurisdictions_block_is_replaced_and_what_is_above_it_kept():
    existing = "# A comment.\ncharter_link_list:\n  url: https://vt.gov\n\njurisdictions:\n  old: https://old\n"

    assert with_jurisdictions(existing, {OREGON_CITY.id: "https://m/oc", ALBANY.id: "https://e/al"}) == (
        "# A comment.\ncharter_link_list:\n  url: https://vt.gov\n\n"
        f"jurisdictions:\n  {ALBANY.id}: https://e/al\n  {OREGON_CITY.id}: https://m/oc\n"
    )


def test_nothing_listed_leaves_no_block():
    assert with_jurisdictions("jurisdictions:\n  old: https://old\n", {}) == "\n"

