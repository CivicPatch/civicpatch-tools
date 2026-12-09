"""The jurisdiction tools: its fields as the jurisdiction GET gives them, the PATCH's body, and its laws, a place or a
state at a time, each through the route's own service."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

import database.jurisdictions as jurisdictions_db
import services.extras_organizations as extras_organizations_service
import services.government_form as government_form_service
import services.jurisdiction_extras as jurisdiction_extras_service
import services.laws as laws_service
from routers.mcp_caller import maintainer_id
from schemas.laws import MAX_SAVES, LawSave
from shared.schemas import JurisdictionExtras

# Raised as a ToolError so the agent reads why; the SDK hides any other exception's message.
AGENT_REFUSALS = (
    ValidationError,
    PermissionError,
    *jurisdiction_extras_service.UNKNOWN_JURISDICTION,
    government_form_service.GovernmentFormNotAtLevel,
    extras_organizations_service.UnknownRole,
    laws_service.UnknownJurisdiction,
    laws_service.UnknownLaw,
    laws_service.DuplicateLaw,
    laws_service.SavedTwice,
)


def add_jurisdiction_tools(server: MCPServer) -> None:
    server.add_tool(
        get_jurisdiction,
        description="A jurisdiction's own fields: government form, governing law, organizations, and its laws under `laws`.",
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
        user_id = maintainer_id(ctx)
        recorded = jurisdiction_extras_service.with_maintainer_as_finder(extras)
        await jurisdiction_extras_service.save_jurisdiction_extras(jurisdiction_ocdid, recorded, user_id)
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
