"""The jurisdiction tools: a maintainer's edit reaches the route's own service, anyone else's is refused."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from routers import mcp_caller
from routers import mcp_jurisdictions
from schemas.common import Identity, UserRole
from schemas.law_source_lists import EntryProblem, EntryProblemKind, LawSourceList, ListEntry, SavedList
from schemas.law_sources import LawSourceChange, SavedLawSource
from shared.schemas import GovernmentForm, JurisdictionExtras, LawSourceKind

_OCDID = "ocd-jurisdiction/country:us/state:ca/place:fresno/government"
_EXTRAS = JurisdictionExtras(extras_government_form=GovernmentForm.MAYOR_COUNCIL)
_LAW_SOURCE = LawSourceChange(kind=LawSourceKind.CODE, url="https://library.municode.com/ca/fresno")
_SAVED = SavedLawSource(id="row-1", jurisdiction_ocdid=_OCDID, added_by_user_id="u-1", **_LAW_SOURCE.model_dump())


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
async def test_a_maintainers_new_law_source_is_saved_as_theirs_and_the_rows_come_back():
    service = mcp_jurisdictions.law_sources_service
    with (
        patch.object(service, "add_law_source", AsyncMock(return_value=_SAVED)) as add,
        patch.object(service, "get_law_sources", AsyncMock(return_value=[_SAVED])),
    ):
        result = await mcp_jurisdictions.add_law_source(_OCDID, _LAW_SOURCE, _ctx(UserRole.MAINTAINERS))

    add.assert_awaited_once_with(_OCDID, _LAW_SOURCE, "u-1")
    assert result == {"law_sources": [_SAVED.model_dump(mode="json")]}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_contributors_law_source_change_is_refused_before_anything_is_saved():
    service = mcp_jurisdictions.law_sources_service
    with (
        patch.object(service, "update_law_source", AsyncMock()) as update,
        patch.object(service, "remove_law_source", AsyncMock()) as remove,
    ):
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.update_law_source(_OCDID, "row-1", _LAW_SOURCE, _ctx(UserRole.CONTRIBUTORS))
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.remove_law_source(_OCDID, "row-1", _ctx(UserRole.CONTRIBUTORS))

    update.assert_not_awaited()
    remove.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_an_unknown_law_source_is_an_error_the_agent_can_read():
    service = mcp_jurisdictions.law_sources_service
    unknown = service.UnknownLawSource("No law source row-9")
    with patch.object(service, "remove_law_source", AsyncMock(side_effect=unknown)):
        with pytest.raises(ToolError, match="No law source row-9"):
            await mcp_jurisdictions.remove_law_source(_OCDID, "row-9", _ctx(UserRole.MAINTAINERS))


_LIST = LawSourceList(
    state="ca", kind=LawSourceKind.CODE, listed_by="Municode", listed_by_url="https://library.municode.com/ca", entries=[ListEntry(name="Fresno")]
)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_maintainers_saved_list_is_theirs_and_answers_with_what_changed():
    answer = SavedList(added=[], changed=[], unchanged_count=1, already_present=[], no_longer_listed=[])
    service = mcp_jurisdictions.law_sources_service
    with patch.object(service, "save_law_source_list", AsyncMock(return_value=answer)) as save:
        result = await mcp_jurisdictions.save_law_source_list(_LIST, _ctx(UserRole.MAINTAINERS))

    save.assert_awaited_once_with(_LIST, "u-1")
    assert result == answer.model_dump(mode="json")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_refused_list_names_its_entries_to_the_agent():
    service = mcp_jurisdictions.law_sources_service
    problem = EntryProblem(entry=ListEntry(name="Dunes City"), problem=EntryProblemKind.NO_MATCH)
    with patch.object(service, "save_law_source_list", AsyncMock(side_effect=service.ListRefused("ca", [problem]))):
        with pytest.raises(ToolError, match="Dunes City: no_match"):
            await mcp_jurisdictions.save_law_source_list(_LIST, _ctx(UserRole.MAINTAINERS))
