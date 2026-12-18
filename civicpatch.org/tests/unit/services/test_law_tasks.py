from unittest.mock import AsyncMock, call, patch

import pytest
from schemas.laws import LawSave, SavedLaws
from shared.schemas import LawKind

from services import law_tasks

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

_CONCORD = "ocd-jurisdiction/country:us/state:nh/place:concord/government"
_DOVER = "ocd-jurisdiction/country:us/state:nh/place:dover/government"
_SAVED = SavedLaws(added=[], changed=[], unchanged=[])


def _save(jurisdiction_ocdid: str, kind: LawKind) -> LawSave:
    return LawSave(jurisdiction_ocdid=jurisdiction_ocdid, kind=kind, url="https://example.gov/law")


async def test_a_save_starts_one_run_per_place_and_none_for_a_place_in_flight():
    saves = [_save(_CONCORD, LawKind.CHARTER), _save(_CONCORD, LawKind.CODE), _save(_DOVER, LawKind.CHARTER)]

    with (
        patch.object(law_tasks.laws_service, "save_laws", AsyncMock(return_value=_SAVED)),
        patch.object(law_tasks.documents_service, "start_law_run", AsyncMock(side_effect=["run-concord", None])) as start,
    ):
        answer = await law_tasks.save_laws_and_collect(saves, "user-1", "local")

    assert start.await_args_list == [call(_CONCORD, "user-1", "local"), call(_DOVER, "user-1", "local")]
    assert answer.pipeline_run_ids == ["run-concord"]
