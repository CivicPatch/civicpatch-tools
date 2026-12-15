import pytest
from datetime import datetime, timezone

from shared.schemas import LawKind, LawVersion, SavedLaw
from shared.utils.run_reports import TriedReason, TriedUrl
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus

from core.law_versions import carries_html, successful_run_report, versions_to_record

pytestmark = pytest.mark.unit

_TEXT = "# Chapter 3: City of Burlington\n\n§ 1. Corporate existence retained.\n"


def test_markdown_passes_and_a_page_does_not():
    assert not carries_html(_TEXT)
    assert not carries_html("**bold** and [a link](/statutes/title/24APPENDIX) and 3 < 5 > 2")
    assert carries_html("<div class='x'>§ 1.</div>")
    assert carries_html("text</p>")
    assert carries_html("<br>")


def _context(state: PipelineRunStatus, tried: list[dict]) -> dict:
    return {"current_state": state.value, "data": {"law_version_ids": ["v1", "v2"], "tried": tried}}


@pytest.mark.parametrize(
    ("kind", "state", "ended_well"),
    [
        (PipelineRunKind.GOVERNING_LAW_COLLECTOR, PipelineRunStatus.SUCCESS, True),
        (PipelineRunKind.GOVERNING_LAW_COLLECTOR, PipelineRunStatus.ERROR, False),
        (PipelineRunKind.ORGANIZATIONS_COLLECTOR, PipelineRunStatus.SUCCESS, False),
    ],
)
def test_only_a_pipeline_1_run_that_ended_well_has_a_report(kind, state, ended_well):
    report = successful_run_report(kind, _context(state, []))

    assert (report is not None) == ended_well


_OCDID = "ocd-jurisdiction/country:us/state:nh/place:nashua/government"
_CHARTER = SavedLaw(id="charter", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://nashuanh.gov/charter.pdf")
_CODE = SavedLaw(id="code", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/NA2698")
_CHAPTER_1 = SavedLaw(
    id="chapter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/print/NA2698?guid=1", part_of_law_id="code"
)
_CHAPTER_2 = SavedLaw(
    id="chapter-2", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/print/NA2698?guid=2", part_of_law_id="code"
)
_LAWS = [_CHARTER, _CODE, _CHAPTER_1, _CHAPTER_2]


def _version(version_id: str, law: SavedLaw) -> LawVersion:
    seen = datetime(2026, 12, 12, tzinfo=timezone.utc)
    return LawVersion(
        id=version_id,
        law_id=law.id,
        kind=law.kind,
        source_url=law.url,
        text_blob_id="blob",
        file_blob_id=None,
        first_seen_at=seen,
        last_checked_at=seen,
        pipeline_run_id="run",
        uploaded_by_user_id=None,
        form_of_government=None,
    )


def test_a_run_that_read_every_law_whole_records_what_it_read():
    read = [_version("new-charter", _CHARTER), _version("new-1", _CHAPTER_1), _version("new-2", _CHAPTER_2)]

    assert versions_to_record(_LAWS, read, [], []) == ["new-charter", "new-1", "new-2"]


def test_a_law_with_a_part_left_unread_keeps_its_previous_versions_and_the_law_read_whole_records_the_new():
    read = [_version("new-charter", _CHARTER), _version("new-1", _CHAPTER_1)]
    previous = [_version("old-1", _CHAPTER_1), _version("old-2", _CHAPTER_2)]
    unread = [TriedUrl(url=_CHAPTER_2.url, reason=TriedReason.CHALLENGED)]

    assert versions_to_record(_LAWS, read, previous, unread) == ["new-charter", "old-1", "old-2"]


def test_a_law_whose_table_of_contents_was_unread_keeps_its_previous_versions():
    previous = [_version("old-charter", _CHARTER)]
    unread = [TriedUrl(url=_CHARTER.url, reason=TriedReason.NOT_THE_TARGET)]

    assert versions_to_record([_CHARTER], [], previous, unread) == ["old-charter"]


def test_a_law_with_a_part_left_unread_keeps_the_previous_version_of_a_part_no_longer_listed():
    dropped = _CHAPTER_2.model_copy(update={"id": "chapter-dropped", "url": "https://ecode360.com/print/NA2698?guid=9"})
    previous = [_version("old-1", _CHAPTER_1), _version("old-dropped", dropped)]
    unread = [TriedUrl(url=_CHAPTER_2.url, reason=TriedReason.CHALLENGED)]

    recorded = versions_to_record([_CODE, _CHAPTER_1, _CHAPTER_2, dropped], [], previous, unread)

    assert recorded == ["old-1", "old-dropped"]
