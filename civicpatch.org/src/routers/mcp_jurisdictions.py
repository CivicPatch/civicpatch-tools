"""The jurisdiction tools: its fields as the jurisdiction GET gives them, the PATCH's body, and its laws, a place or a
state at a time, each through the route's own service."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

import database.jurisdictions as jurisdictions_db
import environment
import services.extras_organizations as extras_organizations_service
import services.government_form as government_form_service
import services.jurisdiction_extras as jurisdiction_extras_service
import services.law_uploads as law_uploads_service
import services.laws as laws_service
from core.government_form_source import FormSourceRefused
from routers.api.law_uploads import LINKS_PATH, UNKNOWN_CONTENT_TYPE
from routers.mcp_caller import maintainer_id
from schemas.pagination import paginated_response, pagination_offset
from schemas.laws import MAX_SAVES, LawSave
from shared.schemas import JurisdictionExtras

# Small enough for a chat to keep a page of places and their laws in view.
LAW_ISSUES_PAGE_SIZE = 10

# Raised as a ToolError so the agent reads why; the SDK hides any other exception's message.
AGENT_REFUSALS = (
    ValidationError,
    PermissionError,
    *jurisdiction_extras_service.UNKNOWN_JURISDICTION,
    government_form_service.GovernmentFormNotAtLevel,
    government_form_service.SetByPerson,
    FormSourceRefused,
    extras_organizations_service.UnknownRole,
    laws_service.UnknownJurisdiction,
    laws_service.UnknownLaw,
    laws_service.DuplicateLaw,
    laws_service.SavedTwice,
    law_uploads_service.UnknownJurisdiction,
    law_uploads_service.UnknownLaw,
    law_uploads_service.PartOfALaw,
)


def add_jurisdiction_tools(server: MCPServer) -> None:
    server.add_tool(
        get_jurisdiction,
        description="A jurisdiction's own fields: government form, organizations, and its laws under `laws`.",
    )
    server.add_tool(
        update_jurisdiction,
        description=(
            "Set a jurisdiction's fields, the same as PATCH /api/v1/jurisdictions/{ocdid}: send only the fields to "
            "change. A field sent replaces what is there: read it with get_jurisdiction first and send the whole "
            "value. Returns the jurisdiction's fields as saved."
        ),
    )
    server.add_tool(
        get_laws,
        description=(
            "Every law saved for a state's jurisdictions (two letters, \"ca\"), each with its place, kind, link, name, "
            "citation and id. Call it before saving a state's laws, to see which places and kinds are already set."
        ),
    )
    server.add_tool(
        save_laws,
        description=(
            "Set laws, one place or a whole state's in one call: each is a place's law of one kind, given by the link "
            "to its table of contents (the page that lists its parts: a code's front page on its publisher, a "
            "charter's contents, a place's ballot measures page), never a chapter or section. A place has one law per "
            "kind: saving its kind again replaces the link there. Add name and citation where the page states them, "
            "and source_url when you found the link on another page. A place's kind twice in one call refuses the "
            "whole call, nothing saved. Answers with every law added, changed (before and after) and unchanged. "
            "Try every link yourself. For any you can't get (refused, challenged, not found, unreadable), tell the "
            "user what failed and exactly how to resolve it, then save what they give you. Never work around a refusal."
        ),
    )
    server.add_tool(
        list_law_issues,
        description=(
            f"Places in a state (two letters, \"me\") where pipeline 1 was refused, challenged or kept out by "
            f"robots.txt, {LAW_ISSUES_PAGE_SIZE} a page by name: the urls that kept it out, and the place's laws with "
            "the ids start_law_upload takes. Work through them one place at a time."
        ),
    )
    server.add_tool(
        start_law_upload,
        description=(
            "A one-time link to send one law's file to civicpatch, for a law pipeline 1 could not download: the "
            "whole law (a PDF, a scanned PDF, a .docx or a saved page), never a chapter. Pipeline 1 reads the file in "
            "place of the law's link from then on. Before sending, tell the person which file is going to which "
            "place's law and wait for their yes. Send it with `command`, from a shell that holds the file; the link "
            "works once and expires at `expires_at`. Never show the token anywhere else."
        ),
    )
    server.add_tool(
        remove_law,
        description="Remove one law and its parts, named by its id in get_jurisdiction's or get_laws' `laws`. Returns the place's laws.",
    )


async def get_jurisdiction(jurisdiction_ocdid: str) -> dict:
    if await jurisdictions_db.get_jurisdiction(jurisdiction_ocdid) is None:
        raise ToolError(f"No such jurisdiction: {jurisdiction_ocdid}")
    details = await government_form_service.jurisdiction_details_fields(jurisdiction_ocdid)
    return details.model_dump(mode="json")


async def update_jurisdiction(jurisdiction_ocdid: str, extras: JurisdictionExtras, ctx: Context) -> dict:
    try:
        await jurisdiction_extras_service.save_jurisdiction_extras(jurisdiction_ocdid, extras, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    details = await government_form_service.jurisdiction_details_fields(jurisdiction_ocdid)
    return details.model_dump(mode="json")


async def get_laws(state: str) -> dict:
    laws = await laws_service.get_state_laws(state)
    return {"laws": [law.model_dump(mode="json") for law in laws]}


async def save_laws(laws: Annotated[list[LawSave], Field(min_length=1, max_length=MAX_SAVES)], ctx: Context) -> dict:
    try:
        answer = await laws_service.save_laws(laws, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return answer.model_dump(mode="json")


async def remove_law(jurisdiction_ocdid: str, law_id: str, ctx: Context) -> dict:
    try:
        await laws_service.remove_law(jurisdiction_ocdid, law_id, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    laws = await laws_service.get_laws(jurisdiction_ocdid)
    return {"laws": [law.model_dump(mode="json") for law in laws]}


async def list_law_issues(state: str, page: int = 1) -> dict:
    page = max(page, 1)
    places, total = await law_uploads_service.get_blocked_places(
        state.lower(), LAW_ISSUES_PAGE_SIZE, pagination_offset(page, LAW_ISSUES_PAGE_SIZE)
    )
    return paginated_response(total, page, LAW_ISSUES_PAGE_SIZE, [place.model_dump(mode="json") for place in places])


async def start_law_upload(jurisdiction_ocdid: str, law_id: str, ctx: Context) -> dict:
    try:
        link = await law_uploads_service.start_law_upload(jurisdiction_ocdid, law_id, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    upload_url = upload_link_url(environment.instance_url(), link.id)
    return {"upload_url": upload_url, "expires_at": link.expires_at.isoformat(), "command": upload_command(upload_url, link.token)}


def upload_link_url(instance_url: str, link_id: str) -> str:
    return f"{instance_url.rstrip('/')}{LINKS_PATH}/{link_id}"


def upload_command(upload_url: str, token: str) -> str:
    # curl labels --data-binary as a form unless told; the route stores the label it is sent.
    return (
        f'curl -sS --fail-with-body -X PUT "{upload_url}" -H "Upload-Token: {token}" '
        f'-H "Content-Type: {UNKNOWN_CONTENT_TYPE}" --data-binary @<file>'
    )
