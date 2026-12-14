import pytest
from runners.pipeline01_governing_law_collector.found_laws import charter_chapters, is_charter_title
from runners.pipeline01_governing_law_collector.schemas import LawParts
from shared.schemas import CollectedLaw, Law, LawKind
from utils.page_links import PageLink

pytestmark = pytest.mark.unit

_OCDID = "ocd-jurisdiction/country:us/state:nh/place:dover/government"
_CODE = CollectedLaw(text=None, url_copy=None, id="code-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/DO0878")
_CHARTER = CollectedLaw(text=None, url_copy=None, id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://dover.nh.gov/charter")
_CHARTER_CHAPTER = PageLink(url="https://ecode360.com/print/DO0878?guid=32591433", text="Charter")
_ZONING = PageLink(url="https://ecode360.com/print/DO0878?guid=1", text="Zoning")


@pytest.mark.parametrize(
    "title",
    ["Charter", "Chapter C: Charter", "The Charter", "City Charter", "Home Rule Charter", "PART I - CHARTER",
     "Revised Charter of City of Laconia, 1995", "Charter of the City of Dover"],
)
def test_a_chapter_titled_as_a_charter_is_one(title: str):
    assert is_charter_title(title)


@pytest.mark.parametrize(
    "title",
    ["Charter Ordinances", "Charter Communications Cable Franchise", "Charter Comparative Table", "Charter Amendment",
     "Charter Boats", "Chapter 52: Charter Schools", "Charter Commission", "Zoning", "Administration of the Charter"],
)
def test_a_chapter_that_only_names_a_charter_is_not_one(title: str):
    assert not is_charter_title(title)


def test_a_codes_charter_chapter_is_the_charter_saved_by_its_page_and_the_code_it_was_found_in():
    found = [LawParts(law=_CODE, part_links=[_ZONING, _CHARTER_CHAPTER], whole=None)]

    assert charter_chapters([_CODE], found).saved == [
        Law(kind=LawKind.CHARTER, url=_CHARTER_CHAPTER.url, name="Charter", source_url=_CODE.url)
    ]


def test_two_charter_chapters_are_left_for_a_person():
    other = PageLink(url="https://ecode360.com/print/DO0878?guid=2", text="The Charter")
    found = [LawParts(law=_CODE, part_links=[_CHARTER_CHAPTER, other], whole=None)]

    chapters = charter_chapters([_CODE], found)

    assert chapters.ambiguous
    assert chapters.saved == []


def test_a_place_with_a_charter_saved_finds_none():
    found = [LawParts(law=_CODE, part_links=[_CHARTER_CHAPTER], whole=None)]

    assert charter_chapters([_CODE, _CHARTER], found).found == []


def test_a_charter_titled_part_of_a_law_that_is_not_a_code_is_not_found():
    statute = _CODE.model_copy(update={"kind": LawKind.STATUTE})

    assert charter_chapters([statute], [LawParts(law=statute, part_links=[_CHARTER_CHAPTER], whole=None)]).found == []
