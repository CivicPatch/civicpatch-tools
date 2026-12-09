from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from runners.pipeline01_governing_law_collector import finders
from runners.pipeline01_governing_law_collector.finders import classification
from runners.pipeline01_governing_law_collector.schemas import GoverningLawCollectorConfig, LawUrl, SearchResult
from shared.schemas import FoundBy, Law, LawKind
from shared.utils.layered_config import GoverningLawConfig

_OREGON_CITY = "ocd-jurisdiction/country:us/state:or/place:oregon_city/government"

pytestmark = pytest.mark.unit
FINDERS = "runners.pipeline01_governing_law_collector.finders"

_STATUTES = Law(kind=LawKind.STATUTE, url="https://or.gov/statutes")
_STATUTE_URL = LawUrl(url=_STATUTES.url, kind=LawKind.STATUTE)


def test_a_places_statutes_are_its_statute_laws():
    charter = Law(kind=LawKind.CHARTER, url="https://lanecountyor.gov/charter")

    assert finders.statute_urls([charter, _STATUTES]) == [_STATUTE_URL]


def test_a_state_with_no_block_gets_its_statutes_and_no_search():
    answer = classification.find([_STATUTE_URL])

    assert (answer.found_by, answer.classification, answer.law_urls) == (FoundBy.CLASSIFICATION, None, [_STATUTE_URL])


_OREGON = GoverningLawConfig.model_validate({
    "charter_terms": ["Charter"],
    "classifications": {"county": {"lsad": ["county"], "governed_by": "charter_else_general_law"}},
})


@pytest.mark.asyncio
async def test_a_place_searches_for_the_charter_with_the_statutes_beside():
    config = GoverningLawCollectorConfig(name="Lane County", url="https://www.lanecountyor.gov", governing_law=_OREGON, laws=[_STATUTES])
    charter = LawUrl(url="https://www.lanecountyor.gov/charter", kind=LawKind.CHARTER)
    searched = AsyncMock(return_value=SearchResult(law_urls=[charter]))

    with patch(f"{FINDERS}.search.find", new=searched):
        answer = await finders.find(config, "run-1", "ocd-jurisdiction/country:us/state:or/county:lane/government", MagicMock())

    assert (answer.found_by, answer.classification) == (FoundBy.SEARCH, "county")
    assert answer.law_urls == [charter, _STATUTE_URL]
    target, _page_test, listed, name, site = searched.await_args.args[:5]
    assert (target, listed, name, site) == (finders.charter_target(_OREGON), [], "Lane County", "https://www.lanecountyor.gov")


@pytest.mark.asyncio
async def test_a_place_with_a_code_library_starts_its_search_there():
    code = Law(kind=LawKind.CODE, url="https://library.municode.com/or/lane_county")
    config = GoverningLawCollectorConfig(name="Lane County", governing_law=_OREGON, laws=[code])
    searched = AsyncMock(return_value=SearchResult(law_urls=[]))

    with patch(f"{FINDERS}.search.find", new=searched):
        await finders.find(config, "run-1", "ocd-jurisdiction/country:us/state:or/county:lane/government", MagicMock())

    assert searched.await_args.args[2] == [code.url]


@pytest.mark.asyncio
async def test_a_vermont_place_with_a_charter_row_starts_its_search_at_its_chapter():
    chapter = Law(kind=LawKind.CHARTER, url="https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/153")
    config = GoverningLawCollectorConfig(name="Stowe town", governing_law=_OREGON, laws=[chapter])
    searched = AsyncMock(return_value=SearchResult(law_urls=[]))

    with patch(f"{FINDERS}.search.find", new=searched):
        await finders.find(config, "run-1", "ocd-jurisdiction/country:us/state:vt/place:stowe/government", MagicMock())

    assert searched.await_args.args[2] == [chapter.url]


def test_the_search_starts_at_a_places_code_and_charter_urls_only():
    code = Law(kind=LawKind.CODE, url="https://library.municode.com/or/oregon_city/codes/municipal_code")
    charter = Law(kind=LawKind.CHARTER, url="https://www.orcity.org/charter")
    ballot = Law(kind=LawKind.BALLOT_MEASURE, url="https://sos.example/results.pdf")

    assert finders.listed_urls([code, charter, ballot]) == [code.url, charter.url]


def test_a_place_is_charter_listed_by_a_charter_row_alone():
    code = Law(kind=LawKind.CODE, url="https://library.municode.com/ca/alameda")
    charter = Law(kind=LawKind.CHARTER, url="https://www.alamedaca.gov/charter")

    assert (finders.charter_listed([code]), finders.charter_listed([code, charter])) == (False, True)


@pytest.mark.asyncio
async def test_a_state_with_no_law_block_finds_nothing_and_asks_no_model():
    config = GoverningLawCollectorConfig(name="Averys gore", governing_law=None, laws=[])

    with patch(f"{FINDERS}.search.find", new=AsyncMock()) as searched:
        answer = await finders.find(config, "run-1", "ocd-jurisdiction/country:us/state:vt/place:averys_gore/government", MagicMock())

    searched.assert_not_awaited()
    assert (answer.found_by, answer.urls) == (FoundBy.CLASSIFICATION, [])
