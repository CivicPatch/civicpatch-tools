import pytest
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus

from core.law_versions import carries_html, versions_read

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
    ("kind", "state", "read"),
    [
        (PipelineRunKind.GOVERNING_LAW_COLLECTOR, PipelineRunStatus.SUCCESS, ["v1", "v2"]),
        (PipelineRunKind.GOVERNING_LAW_COLLECTOR, PipelineRunStatus.ERROR, []),
        (PipelineRunKind.ORGANIZATIONS_COLLECTOR, PipelineRunStatus.SUCCESS, []),
    ],
)
def test_only_a_pipeline_1_run_that_ended_well_has_versions_read(kind, state, read):
    assert versions_read(kind, _context(state, [])) == read


def test_a_run_that_left_a_part_unread_records_nothing():
    unread = [{"url": "https://ecode360.com/print/X?guid=1", "reason": "challenged"}]

    assert versions_read(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _context(PipelineRunStatus.SUCCESS, unread)) == []
