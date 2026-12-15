from datetime import datetime, timezone

import pytest

from core.documents import FailingRuns, LawDocuments, blocked_download, starts_a_law_run, with_documents
from pydantic import ValidationError

from schemas.documents import DocumentDescription, DocumentKind, DocumentTag, ObtainedHow
from shared.schemas import LawDocument, LawKind, SavedLaw
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl
from shared.utils.statuses import PipelineRunKind

pytestmark = pytest.mark.unit

_OCDID = "ocd-jurisdiction/country:us/state:me/place:bar_harbor/government"
_CHARTER = SavedLaw(id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://library.municode.com/me/bar_harbor")
_CODE = SavedLaw(id="code-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/BA1234")
_STATUTES = SavedLaw(id="statutes-1", jurisdiction_ocdid=_OCDID, kind=LawKind.STATUTE, url="https://legislature.maine.gov/statutes/30-A")
_LINKED = LawDocument(id="document-1", created_at=datetime(2026, 12, 10, tzinfo=timezone.utc))
_COPY = LawDocument(id="document-2", created_at=datetime(2026, 12, 11, tzinfo=timezone.utc))


def test_each_law_is_told_its_text_and_the_copy_of_its_url_and_a_law_with_neither_reads_the_web():
    found = [
        LawDocuments(law_id=_CHARTER.id, text=_LINKED, url_copy=_COPY),
        LawDocuments(law_id=_CODE.id, text=None, url_copy=_COPY),
    ]

    collected = with_documents([_CHARTER, _CODE, _STATUTES], found)

    assert [(law.id, law.text, law.url_copy) for law in collected] == [
        (_CHARTER.id, _LINKED, _COPY),
        (_CODE.id, None, _COPY),
        (_STATUTES.id, None, None),
    ]
    assert collected[0].model_dump(exclude={"text", "url_copy"}) == _CHARTER.model_dump()


def test_every_law_kind_is_a_document_kind_so_a_laws_text_keeps_its_kind():
    assert {kind.value for kind in LawKind} <= {kind.value for kind in DocumentKind}


def _described(law_id: str | None = None, copy_of_url: str | None = None) -> DocumentDescription:
    return DocumentDescription(
        title="Bar Harbor town charter", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED,
        law_id=law_id, copy_of_url=copy_of_url,
    )


def test_a_laws_text_or_a_copy_of_a_law_url_starts_a_law_run_and_any_other_document_does_not():
    assert starts_a_law_run(_described(law_id=_CHARTER.id), [_CHARTER])
    assert starts_a_law_run(_described(copy_of_url=_CODE.url), [_CHARTER, _CODE])
    assert not starts_a_law_run(_described(copy_of_url="https://barharbormaine.gov/council"), [_CHARTER, _CODE])
    assert not starts_a_law_run(_described(), [_CHARTER, _CODE])


@pytest.mark.parametrize("tag", [DocumentTag.PARTIAL, DocumentTag.DRAFT])
def test_a_partial_or_draft_document_is_never_a_laws_text(tag):
    with pytest.raises(ValidationError, match="never tagged"):
        DocumentDescription(
            title="Charter, articles 1 to 3", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED,
            law_id=_CHARTER.id, tags=frozenset({tag}),
        )
    DocumentDescription(
        title="Charter, articles 1 to 3", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED,
        tags=frozenset({tag}),
    )


_OTHER_PLACE_LAW = SavedLaw(
    id="charter-2", jurisdiction_ocdid="ocd-jurisdiction/country:us/state:me/place:camden/government",
    kind=LawKind.CHARTER, url="https://library.municode.com/me/camden",
)


def test_a_blocked_download_splits_the_urls_that_kept_the_pipeline_out_from_those_not_read_and_keeps_only_its_places_laws():
    detail = MissDetail(
        missing=Missing.LAW,
        tried=[
            TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED),
            TriedUrl(url="https://barharbormaine.gov/charter", reason=TriedReason.NOT_THE_TARGET),
            TriedUrl(url=_CODE.url, reason=TriedReason.DISALLOWED_BY_ROBOTS),
        ],
        skipped_urls=[],
        missing_kinds=[LawKind.CHARTER],
    )
    failing = FailingRuns(since=datetime(2026, 12, 1, tzinfo=timezone.utc), runs=3)

    download = blocked_download(
        _OCDID, "Bar Harbor", PipelineRunKind.GOVERNING_LAW_COLLECTOR, detail, failing, [_CHARTER, _OTHER_PLACE_LAW, _CODE]
    )

    assert download.blocked == [
        TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED),
        TriedUrl(url=_CODE.url, reason=TriedReason.DISALLOWED_BY_ROBOTS),
    ]
    assert download.not_read == [TriedUrl(url="https://barharbormaine.gov/charter", reason=TriedReason.NOT_THE_TARGET)]
    assert download.laws == [_CHARTER, _CODE]
    assert download.missing_kinds == [LawKind.CHARTER]
    assert (download.jurisdiction_name, download.pipeline_kind, download.missing, download.failing) == (
        "Bar Harbor", PipelineRunKind.GOVERNING_LAW_COLLECTOR, Missing.LAW, failing
    )

