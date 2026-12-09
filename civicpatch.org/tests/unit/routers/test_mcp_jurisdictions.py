"""The jurisdiction tools: a maintainer's edit reaches the route's own service, anyone else's is refused."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from routers import mcp_caller
from routers import mcp_jurisdictions
from schemas.common import Identity, UserRole
from schemas.laws import LawSave, SavedLaws
from shared.schemas import GovernmentForm, JurisdictionExtras, LawKind, SavedLaw

_OCDID = "ocd-jurisdiction/country:us/state:ca/place:fresno/government"
_EXTRAS = JurisdictionExtras(extras_government_form=GovernmentForm.MAYOR_COUNCIL)
_LAW = LawSave(jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://library.municode.com/ca/fresno")
_SAVED = SavedLaw(id="row-1", added_by_user_id="u-1", **_LAW.model_dump())


def _ctx(role: UserRole) -> SimpleNamespace:
    identity = Identity(type="user_key", provider="p", provider_user_id="u", email=None, role=role.value, user_id="u-1")
    state = SimpleNamespace(**{mcp_caller.CALLER_STATE: identity})
    return SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(state=state)))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_maintainers_edit_is_saved_as_theirs_through_the_patchs_service():
    details = SimpleNamespace(model_dump=lambda mode: {"extras_government_form": "mayor_council"})
    with (
        patch.object(mcp_jurisdictions.jurisdiction_extras_service, "save_jurisdiction_extras", AsyncMock()) as save,
        patch.object(mcp_jurisdictions.government_form_service, "jurisdiction_details_fields", AsyncMock(return_value=details)),
    ):
        result = await mcp_jurisdictions.update_jurisdiction(_OCDID, _EXTRAS, _ctx(UserRole.MAINTAINERS))

    save.assert_awaited_once_with(_OCDID, _EXTRAS, "u-1")
    assert result == {"extras_government_form": "mayor_council"}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_contributors_edit_is_refused_before_anything_is_saved():
    with patch.object(mcp_jurisdictions.jurisdiction_extras_service, "save_jurisdiction_extras", AsyncMock()) as save:
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.update_jurisdiction(_OCDID, _EXTRAS, _ctx(UserRole.CONTRIBUTORS))

    save.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_an_unknown_jurisdiction_is_an_error_the_agent_can_read():
    unknown = mcp_jurisdictions.jurisdiction_extras_service.UNKNOWN_JURISDICTION[0]("no such place")
    with patch.object(mcp_jurisdictions.jurisdiction_extras_service, "save_jurisdiction_extras", AsyncMock(side_effect=unknown)):
        with pytest.raises(ToolError, match="no such place"):
            await mcp_jurisdictions.update_jurisdiction(_OCDID, _EXTRAS, _ctx(UserRole.MAINTAINERS))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_reading_a_jurisdiction_gives_the_gets_fields():
    details = SimpleNamespace(model_dump=lambda mode: {"extras_government_form": "mayor_council"})
    with (
        patch.object(mcp_jurisdictions.jurisdictions_db, "get_jurisdiction", AsyncMock(return_value={"data": {}})),
        patch.object(mcp_jurisdictions.government_form_service, "jurisdiction_details_fields", AsyncMock(return_value=details)) as fields,
    ):
        result = await mcp_jurisdictions.get_jurisdiction(_OCDID)

    fields.assert_awaited_once_with(_OCDID)
    assert result == {"extras_government_form": "mayor_council"}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_reading_an_unknown_jurisdiction_is_an_error_not_empty_fields():
    with patch.object(mcp_jurisdictions.jurisdictions_db, "get_jurisdiction", AsyncMock(return_value=None)):
        with pytest.raises(ToolError, match="No such jurisdiction"):
            await mcp_jurisdictions.get_jurisdiction(_OCDID)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_maintainers_saved_laws_are_theirs_and_answer_with_what_changed():
    answer = SavedLaws(added=[_SAVED], changed=[], unchanged=[])
    service = mcp_jurisdictions.laws_service
    with patch.object(service, "save_laws", AsyncMock(return_value=answer)) as save:
        result = await mcp_jurisdictions.save_laws([_LAW], _ctx(UserRole.MAINTAINERS))

    save.assert_awaited_once_with([_LAW], "u-1")
    assert result == answer.model_dump(mode="json")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_contributors_law_change_is_refused_before_anything_is_saved():
    service = mcp_jurisdictions.laws_service
    with (
        patch.object(service, "save_laws", AsyncMock()) as save,
        patch.object(service, "remove_law", AsyncMock()) as remove,
    ):
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.save_laws([_LAW], _ctx(UserRole.CONTRIBUTORS))
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.remove_law(_OCDID, "row-1", _ctx(UserRole.CONTRIBUTORS))

    save.assert_not_awaited()
    remove.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_kind_saved_twice_is_an_error_the_agent_can_read():
    service = mcp_jurisdictions.laws_service
    twice = service.SavedTwice(f"Not saved: {_OCDID} has two code laws in one call; send one.")
    with patch.object(service, "save_laws", AsyncMock(side_effect=twice)):
        with pytest.raises(ToolError, match="two code laws"):
            await mcp_jurisdictions.save_laws([_LAW, _LAW], _ctx(UserRole.MAINTAINERS))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_removed_law_answers_with_the_places_laws_left():
    service = mcp_jurisdictions.laws_service
    with (
        patch.object(service, "remove_law", AsyncMock()) as remove,
        patch.object(service, "get_laws", AsyncMock(return_value=[_SAVED])),
    ):
        result = await mcp_jurisdictions.remove_law(_OCDID, "row-9", _ctx(UserRole.MAINTAINERS))

    remove.assert_awaited_once_with(_OCDID, "row-9", "u-1")
    assert result == {"laws": [_SAVED.model_dump(mode="json")]}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_an_unknown_law_is_an_error_the_agent_can_read():
    service = mcp_jurisdictions.laws_service
    with patch.object(service, "remove_law", AsyncMock(side_effect=service.UnknownLaw("No law row-9"))):
        with pytest.raises(ToolError, match="No law row-9"):
            await mcp_jurisdictions.remove_law(_OCDID, "row-9", _ctx(UserRole.MAINTAINERS))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_states_laws_come_back():
    service = mcp_jurisdictions.laws_service
    with patch.object(service, "get_state_laws", AsyncMock(return_value=[_SAVED])) as get:
        result = await mcp_jurisdictions.get_laws("ca")

    get.assert_awaited_once_with("ca")
    assert result == {"laws": [_SAVED.model_dump(mode="json")]}
