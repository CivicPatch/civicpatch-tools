import pytest
from shared.utils import url_utils


# format_url

def test_format_url_adds_scheme():
    assert url_utils.format_url("example.com") == "https://example.com"

def test_format_url_lowercases_scheme():
    # Full equality, not startswith: the prefix assertion passed on the broken output
    # "https://https://example.com/Path", which is exactly the bug it was named for.
    assert url_utils.format_url("HTTPS://example.com/Path") == "https://example.com/Path"

def test_format_url_does_not_prepend_a_second_scheme_to_an_uppercase_one():
    assert (
        url_utils.format_url("HTTP://WWW.LaPorteTX.gov/691/Mayor")
        == "http://www.laportetx.gov/691/Mayor"
    )

def test_format_url_adds_scheme_to_a_host_beginning_http():
    assert url_utils.format_url("httpbin.org/x") == "https://httpbin.org/x"

def test_format_url_lowercases_host():
    assert url_utils.format_url("https://EXAMPLE.COM/Path") == "https://example.com/Path"

def test_format_url_preserves_path_case():
    assert url_utils.format_url("https://example.com/CityCouncil") == "https://example.com/CityCouncil"

def test_format_url_preserves_trailing_slash():
    assert url_utils.format_url("https://example.com/path/") == "https://example.com/path/"

def test_format_url_preserves_www():
    assert url_utils.format_url("https://www.example.com/path") == "https://www.example.com/path"


# same_url

def test_same_url_www_vs_non_www():
    assert url_utils.same_url("https://www.example.com/path", "https://example.com/path")

def test_same_url_path_case_insensitive():
    assert url_utils.same_url("https://example.com/CityCouncil", "https://example.com/citycouncil")

def test_same_url_different_paths():
    assert not url_utils.same_url("https://example.com/council", "https://example.com/mayor")

def test_same_url_trailing_slash_vs_none():
    assert url_utils.same_url("https://example.com/path/", "https://example.com/path")

def test_same_url_http_vs_https():
    assert url_utils.same_url("http://www.example.com/board.htm", "https://example.com/board.htm")

def test_same_url_ignores_fragment():
    """A fragment addresses a position in a document, not another document."""
    assert url_utils.same_url("https://example.com/council#top", "https://example.com/council")

def test_same_url_ignores_differing_fragments():
    assert url_utils.same_url("https://example.com/council#a", "https://example.com/council#b")

def test_same_url_trailing_slash_before_a_fragment():
    """rstrip on the whole string could not reach a slash with a fragment after it."""
    assert url_utils.same_url("https://example.com/council/#top", "https://example.com/council")

def test_same_url_trailing_slash_before_a_query():
    assert url_utils.same_url("https://example.com/council/?x=1", "https://example.com/council?x=1")

def test_same_url_keeps_distinct_queries_apart():
    assert not url_utils.same_url("https://example.com/p?x=1", "https://example.com/p?x=2")


# other_scheme

def test_other_scheme_upgrades_http():
    assert url_utils.other_scheme("http://aroostook.me.us") == "https://aroostook.me.us"

def test_other_scheme_downgrades_https():
    assert url_utils.other_scheme("https://example.com/council/") == "http://example.com/council/"

def test_other_scheme_of_a_bare_host_is_http():
    assert url_utils.other_scheme("example.com/council") == "http://example.com/council"


def test_same_domain_accepts_a_bare_domain_or_a_url_on_either_side():
    assert url_utils.same_domain("www.nederlandco.gov", "https://nederlandco.gov/1231/Board-of-Trustees")
    assert url_utils.same_domain("https://www.nederlandco.gov/1231/Board-of-Trustees", "nederlandco.gov/1490")


def test_same_domain_rejects_another_host():
    assert not url_utils.same_domain("seattle.gov", "https://evilseattle.gov/council")
    assert not url_utils.same_domain("seattle.gov", "https://seattle.gov.example.com/council")


def test_same_domain_rejects_a_link_with_no_host():
    assert not url_utils.same_domain("https://townofrowley.net/", "/board-selectmen")


def test_a_link_must_be_a_web_address_or_absent():
    assert url_utils.refuse_non_web_url(None) is None
    assert url_utils.refuse_non_web_url("https://library.municode.com/ca/fresno") == "https://library.municode.com/ca/fresno"
    for bad in ("javascript:alert(1)", "ftp://example.gov/charter", "https://localhost/charter"):
        with pytest.raises(ValueError):
            url_utils.refuse_non_web_url(bad)
