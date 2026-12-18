"""The jurisdiction tools: a maintainer's edit reaches the route's own service, anyone else's is refused."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from core.document_uploads import PartOfALaw
from routers import mcp_caller
from routers import mcp_jurisdictions
from schemas.common import Identity, UserRole
from schemas.documents import DocumentDescription, DocumentKind, DocumentToUpload, ObtainedHow
from schemas.laws import LawSave, SavedLaws
from services.law_tasks import SavedAndStarted
from shared.schemas import GovernmentForm, JurisdictionExtras, LawKind, SavedLaw
from shared.utils.law_zip import LawZipManifest
from shared.utils.law_zip_check import NONE_MARKED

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
async def test_a_maintainers_saved_laws_are_theirs_and_answer_with_what_changed_and_the_runs_started():
    saved = SavedLaws(added=[_SAVED], changed=[], unchanged=[])
    answer = SavedAndStarted(saved=saved, pipeline_run_ids=["run-1"])
    service = mcp_jurisdictions.law_tasks_service
    with patch.object(service, "save_laws_and_collect", AsyncMock(return_value=answer)) as save:
        result = await mcp_jurisdictions.save_laws([_LAW], _ctx(UserRole.MAINTAINERS))

    save.assert_awaited_once_with([_LAW], "u-1", mcp_jurisdictions.DISPATCH_MODE)
    assert result == {**saved.model_dump(mode="json"), "pipeline_run_ids": ["run-1"]}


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


_LINK = mcp_jurisdictions.documents_service.UploadLink(
    jurisdiction_ocdid=_OCDID,
    title="Fresno city charter",
    id="link-1",
    token="tok-1",
    expires_at=datetime(2026, 12, 10, 12, 15, tzinfo=timezone.utc),
)
_TO_UPLOAD = [
    DocumentToUpload(
        jurisdiction_ocdid=_OCDID,
        description=DocumentDescription(
            title="Fresno city charter", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED, law_id="row-1"
        ),
    )
]


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_maintainers_upload_links_are_theirs_and_answer_one_script_to_send_the_files():
    with (
        patch.object(mcp_jurisdictions.documents_service, "start_uploads", AsyncMock(return_value=[_LINK])) as start,
        patch.object(mcp_jurisdictions.environment, "instance_url", return_value="https://civicpatch.org/"),
    ):
        result = await mcp_jurisdictions.start_uploads(_TO_UPLOAD, _ctx(UserRole.MAINTAINERS))

    start.assert_awaited_once_with(_TO_UPLOAD, "u-1")
    assert result == {
        "links": [
            {"id": "link-1", "jurisdiction_ocdid": _OCDID, "title": "Fresno city charter", "expires_at": "2026-12-10T12:15:00+00:00"}
        ],
        "script": (
            'curl -sS --fail-with-body -X PUT "https://civicpatch.org/api/v1/upload-links/link-1" '
            '-H "Upload-Token: tok-1" -H "Content-Type: application/octet-stream" --data-binary @"<file for link link-1>"'
        ),
    }


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_contributor_gets_no_upload_links():
    with patch.object(mcp_jurisdictions.documents_service, "start_uploads", AsyncMock()) as start:
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.start_uploads(_TO_UPLOAD, _ctx(UserRole.CONTRIBUTORS))

    start.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_upload_links_for_a_part_of_a_law_are_an_error_the_agent_can_read():
    part = PartOfALaw("Law row-2 is a part of law row-1")
    with patch.object(mcp_jurisdictions.documents_service, "start_uploads", AsyncMock(side_effect=part)):
        with pytest.raises(ToolError, match="part of law row-1"):
            await mcp_jurisdictions.start_uploads(_TO_UPLOAD, _ctx(UserRole.MAINTAINERS))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_blocked_downloads_come_a_page_at_a_time_for_the_lowercased_state():
    download = SimpleNamespace(model_dump=lambda mode: {"jurisdiction_ocdid": _OCDID})
    with patch.object(
        mcp_jurisdictions.documents_service, "get_blocked_downloads", AsyncMock(return_value=([download], 11))
    ) as get:
        result = await mcp_jurisdictions.list_blocked_downloads("ME", page=2)

    page_size = mcp_jurisdictions.BLOCKED_DOWNLOADS_PAGE_SIZE
    get.assert_awaited_once_with("me", mcp_jurisdictions.LISTED_ISSUE_TYPES, page_size, page_size)
    assert result["data"] == [{"jurisdiction_ocdid": _OCDID}]
    assert (result["total_items"], result["page"]) == (11, 2)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_contributor_sees_no_documents():
    with patch.object(mcp_jurisdictions.documents_service, "get_documents", AsyncMock()) as get:
        with pytest.raises(ToolError, match="maintainer"):
            await mcp_jurisdictions.list_documents(_OCDID, _ctx(UserRole.CONTRIBUTORS))

    get.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_maintainer_removes_a_document_as_theirs_and_gets_the_places_documents():
    with (
        patch.object(mcp_jurisdictions.documents_service, "remove_document", AsyncMock()) as remove,
        patch.object(mcp_jurisdictions.documents_service, "get_documents", AsyncMock(return_value=[])),
    ):
        result = await mcp_jurisdictions.remove_document(_OCDID, "document-1", _ctx(UserRole.MAINTAINERS))

    remove.assert_awaited_once_with(_OCDID, "document-1", "u-1")
    assert result == {"documents": []}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_batch_with_a_statute_answers_the_zips_manifest_schema_and_one_without_does_not():
    statute = [
        DocumentToUpload(
            jurisdiction_ocdid="ocd-jurisdiction/country:us/state:nh/government",
            description=_TO_UPLOAD[0].description.model_copy(update={"kind": DocumentKind.STATUTE}),
        )
    ]
    with (
        patch.object(mcp_jurisdictions.documents_service, "start_uploads", AsyncMock(return_value=[_LINK])),
        patch.object(mcp_jurisdictions.environment, "instance_url", return_value="https://civicpatch.org/"),
    ):
        with_statute = await mcp_jurisdictions.start_uploads(statute, _ctx(UserRole.MAINTAINERS))
        without = await mcp_jurisdictions.start_uploads(_TO_UPLOAD, _ctx(UserRole.MAINTAINERS))

    assert with_statute["manifest_schema"] == LawZipManifest.model_json_schema()
    assert "manifest_schema" not in without


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_manifest_check_answers_the_shared_checks_result_as_json():
    entry = {
        "paths": ["III/41/41-mrg.htm"],
        "source_url": "https://gc.nh.gov/rsa/html/III/41/41-mrg.htm",
        "title": "Title III",
        "chapter": "41",
        "heading": "Selectmen in Towns",
        "form_of_government": False,
    }

    quote = "Every town, at the annual meeting, shall choose, by ballot, one selectman to hold office for 3 years."
    marked = {**entry, "form_of_government": True, "form_of_government_quote": quote}
    good = await mcp_jurisdictions.check_law_manifest(json.dumps({"entries": [marked]}))
    unmarked = await mcp_jurisdictions.check_law_manifest(json.dumps({"entries": [entry]}))

    assert good == {
        "chapters": 1,
        "marked": 1,
        "titles": [{"title": "Title III", "chapters": 1}],
        "marked_chapters": [{"title": "Title III", "chapter": "41", "quote": quote}],
    }
    assert unmarked == {"problems": [NONE_MARKED]}
