from datetime import datetime, timezone

import pytest

from core.law_uploads import with_uploads
from shared.schemas import LawKind, LawUpload, SavedLaw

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
