import pytest
from datetime import datetime, timezone

from core.documents import BlockedDownload, FailingRuns
from core.law_reads import PendingLawIssue
from core.law_tasks import LawTaskFacts, LawTaskKind, TaskPlace, next_law_task, places_to_collect
from schemas.laws import LawSave
from shared.schemas import LawKind
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl, UnverifiedMark, UnverifiedMarksDetail
from shared.utils.statuses import PipelineRunKind

pytestmark = pytest.mark.unit

_STATE = TaskPlace(jurisdiction_ocdid="ocd-jurisdiction/country:us/state:nh/government", name="New Hampshire")
_CONCORD = "ocd-jurisdiction/country:us/state:nh/place:concord/government"
_DOVER = "ocd-jurisdiction/country:us/state:nh/place:dover/government"
_NOT_READ = [TriedUrl(url="https://gc.nh.gov/rsa/html/III/41/41-mrg.htm", reason=TriedReason.NOT_THE_TARGET)]
_MARK = UnverifiedMark(title="Title III", chapter="41", source_url=_NOT_READ[0].url, quote="The mayor")
_FAILING = FailingRuns(since=datetime(2026, 12, 1, tzinfo=timezone.utc), runs=1)


def _download(jurisdiction_ocdid: str, name: str) -> BlockedDownload:
    return BlockedDownload(
        jurisdiction_ocdid=jurisdiction_ocdid,
        jurisdiction_name=name,
        pipeline_kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR,
        missing=Missing.LAW,
        missing_kinds=[LawKind.CHARTER],
        blocked=[],
        not_read=[],
        failing=_FAILING,
        laws=[],
    )


_CONCORD_MISS = _download(_CONCORD, "Concord")
_DOVER_MISS = _download(_DOVER, "Dover")


def _facts(**changes) -> LawTaskFacts:
    facts = LawTaskFacts(
        state=_STATE,
        statute_stored=True,
        statute_miss=None,
        quote_miss=None,
        place_misses=[],
        places_with_misses=0,
        in_flight=frozenset(),
    )
    return facts.model_copy(update=changes)


def test_the_states_run_in_flight_is_a_wait_even_before_its_statute_is_stored():
    task = next_law_task(_facts(statute_stored=False, in_flight=frozenset({_STATE.jurisdiction_ocdid})))

    assert task.kind == LawTaskKind.WAIT
    assert task.places == [_STATE]


def test_no_statute_stored_is_collect_statute():
    assert next_law_task(_facts(statute_stored=False)).kind == LawTaskKind.COLLECT_STATUTE


def test_a_quote_not_found_on_the_statute_is_fix_statute_naming_it():
    task = next_law_task(_facts(quote_miss=UnverifiedMarksDetail(unverified_marks=[_MARK])))

    assert task.kind == LawTaskKind.FIX_STATUTE
    assert task.unverified_marks == [_MARK]
    assert task.not_read == []


def test_a_chapter_the_statutes_run_did_not_read_is_fix_statute_naming_it():
    miss = PendingLawIssue(detail=MissDetail(missing=Missing.LAW, tried=_NOT_READ, skipped_urls=[]), failing=_FAILING)

    task = next_law_task(_facts(statute_miss=miss, place_misses=[_CONCORD_MISS], places_with_misses=1))

    assert task.kind == LawTaskKind.FIX_STATUTE
    assert task.not_read == _NOT_READ


def test_a_places_miss_after_a_clean_statute_is_find_law_for_the_first_place():
    task = next_law_task(_facts(place_misses=[_CONCORD_MISS, _DOVER_MISS], places_with_misses=2))

    assert task.kind == LawTaskKind.FIND_LAW
    assert task.place == _CONCORD_MISS
    assert task.places_with_misses == 2


def test_a_place_whose_run_is_in_flight_is_skipped():
    task = next_law_task(_facts(place_misses=[_CONCORD_MISS, _DOVER_MISS], in_flight=frozenset({_CONCORD})))

    assert task.kind == LawTaskKind.FIND_LAW
    assert task.place == _DOVER_MISS


def test_every_place_left_in_flight_is_a_wait_naming_them():
    task = next_law_task(_facts(place_misses=[_CONCORD_MISS, _DOVER_MISS], in_flight=frozenset({_CONCORD, _DOVER})))

    assert task.kind == LawTaskKind.WAIT
    assert [place.name for place in task.places] == ["Concord", "Dover"]


def test_nothing_left_is_done():
    assert next_law_task(_facts()).kind == LawTaskKind.DONE


def _save(jurisdiction_ocdid: str, kind: LawKind) -> LawSave:
    return LawSave(jurisdiction_ocdid=jurisdiction_ocdid, kind=kind, url="https://example.gov/law")


def test_a_place_saved_twice_is_collected_once_and_the_state_never():
    saves = [_save(_CONCORD, LawKind.CHARTER), _save(_CONCORD, LawKind.CODE), _save(_STATE.jurisdiction_ocdid, LawKind.STATUTE)]

    assert places_to_collect(saves) == [_CONCORD]
