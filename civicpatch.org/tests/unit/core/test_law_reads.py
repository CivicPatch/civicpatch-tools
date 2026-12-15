from datetime import datetime, timezone

import pytest

from core.documents import FailingRuns
from core.law_reads import PendingLawIssue, law_reads
from shared.schemas import LawKind, LawVersion, SavedLaw
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl

pytestmark = pytest.mark.unit

_OCDID = "ocd-jurisdiction/country:us/state:me/place:bar_harbor/government"
_JANUARY = datetime(2026, 1, 1, tzinfo=timezone.utc)
_JUNE = datetime(2026, 6, 1, tzinfo=timezone.utc)
_CHARTER = SavedLaw(id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://bar.example/charter")
_CODE = SavedLaw(id="code-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/BA1234")


def _part(number: int) -> SavedLaw:
    return SavedLaw(
        id=f"code-part-{number}",
        jurisdiction_ocdid=_OCDID,
        kind=LawKind.CODE,
        url=f"https://ecode360.com/BA1234/{number}",
        part_of_law_id=_CODE.id,
    )


def _version(law_id: str, checked_at: datetime) -> LawVersion:
    return LawVersion(
        id=f"version-of-{law_id}",
        law_id=law_id,
        kind=LawKind.CODE,
        source_url="https://ecode360.com/BA1234",
        text_blob_id="blob-1",
        file_blob_id=None,
        first_seen_at=checked_at,
        last_checked_at=checked_at,
        pipeline_run_id="run-1",
        uploaded_by_user_id=None,
        form_of_government=None,
    )


def _issue(*tried: TriedUrl) -> PendingLawIssue:
    return PendingLawIssue(
        detail=MissDetail(missing=Missing.LAW, tried=list(tried), skipped_urls=[]),
        failing=FailingRuns(since=_JANUARY, runs=3),
    )


def test_a_law_with_parts_is_read_when_its_newest_part_was_and_counts_them():
    parts = [_part(1), _part(2)]
    versions = [_version(parts[0].id, _JANUARY), _version(parts[1].id, _JUNE)]

    [read] = law_reads([_CODE], parts, versions, None)

    assert (read.last_read_at, read.parts) == (_JUNE, 2)


def test_a_law_without_parts_is_read_as_itself_and_one_never_read_has_no_date():
    [charter, code] = law_reads([_CHARTER, _CODE], [], [_version(_CHARTER.id, _JANUARY)], None)

    assert (charter.last_read_at, charter.parts) == (_JANUARY, 0)
    assert code.last_read_at is None


def test_only_the_law_whose_link_failed_carries_the_failure_and_the_runs_in_a_row():
    issue = _issue(TriedUrl(url=_CODE.url, reason=TriedReason.REFUSED))

    [charter, code] = law_reads([_CHARTER, _CODE], [], [], issue)

    assert (charter.failure, charter.failing_runs) == (None, 0)
    assert (code.failure, code.failing_runs) == (TriedReason.REFUSED, 3)


def test_a_failed_part_is_not_its_laws_failure():
    issue = _issue(TriedUrl(url=_part(1).url, reason=TriedReason.FAILED))

    [code] = law_reads([_CODE], [_part(1)], [], issue)

    assert (code.failure, code.failing_runs) == (None, 0)


def test_a_failure_with_no_streak_has_no_runs():
    issue = PendingLawIssue(
        detail=MissDetail(missing=Missing.LAW, tried=[TriedUrl(url=_CODE.url, reason=TriedReason.REFUSED)], skipped_urls=[]),
        failing=None,
    )

    [code] = law_reads([_CODE], [], [], issue)

    assert (code.failure, code.failing_runs) == (TriedReason.REFUSED, 0)
