from datetime import datetime, timezone

import pytest

from core.law_uploads import blocked_place, with_uploads
from shared.schemas import LawKind, LawUpload, SavedLaw
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl

pytestmark = pytest.mark.unit

_OCDID = "ocd-jurisdiction/country:us/state:me/place:bar_harbor/government"
_CHARTER = SavedLaw(id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://library.municode.com/me/bar_harbor")
_CODE = SavedLaw(id="code-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/BA1234")
_UPLOAD = LawUpload(
    id="upload-1",
    law_id=_CHARTER.id,
    url=_CHARTER.url,
    file_blob_id="blob-1",
    uploaded_by_user_id="user-1",
    created_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
)


def test_each_law_carries_its_own_upload_and_a_law_without_one_carries_none():
    collected = with_uploads([_CHARTER, _CODE], [_UPLOAD])

    assert [(law.id, law.upload) for law in collected] == [(_CHARTER.id, _UPLOAD), (_CODE.id, None)]
    assert collected[0].model_dump(exclude={"upload"}) == _CHARTER.model_dump()


_OTHER_PLACE_LAW = SavedLaw(
    id="charter-2", jurisdiction_ocdid="ocd-jurisdiction/country:us/state:me/place:camden/government",
    kind=LawKind.CHARTER, url="https://library.municode.com/me/camden",
)


def test_a_blocked_place_keeps_the_urls_that_kept_pipeline_1_out_and_only_its_own_laws():
    detail = MissDetail(
        missing=Missing.CHARTER,
        tried=[
            TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED),
            TriedUrl(url="https://barharbormaine.gov/charter", reason=TriedReason.NOT_THE_TARGET),
            TriedUrl(url=_CODE.url, reason=TriedReason.DISALLOWED_BY_ROBOTS),
        ],
        skipped_urls=[],
    )

    place = blocked_place(_OCDID, "Bar Harbor", detail, [_CHARTER, _OTHER_PLACE_LAW, _CODE])

    assert place.blocked == [
        TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED),
        TriedUrl(url=_CODE.url, reason=TriedReason.DISALLOWED_BY_ROBOTS),
    ]
    assert place.laws == [_CHARTER, _CODE]
    assert (place.jurisdiction_name, place.missing) == ("Bar Harbor", Missing.CHARTER)
