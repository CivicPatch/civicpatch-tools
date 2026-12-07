"""The jurisdiction tools: its fields as the jurisdiction GET gives them, the PATCH's body, and its law sources one row at a
time, each through the route's own service."""

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

import database.jurisdictions as jurisdictions_db
import services.extras_organizations as extras_organizations_service
import services.government_form as government_form_service
import services.jurisdiction_extras as jurisdiction_extras_service
import services.law_sources as law_sources_service
from routers.mcp_caller import maintainer_id
from schemas.law_source_lists import LawSourceList
from schemas.law_sources import LawSourceChange
from shared.schemas import JurisdictionExtras

# Raised as a ToolError so the agent reads why; the SDK hides any other exception's message.
AGENT_REFUSALS = (
    ValidationError,
    PermissionError,
    *jurisdiction_extras_service.UNKNOWN_JURISDICTION,
    government_form_service.GovernmentFormNotAtLevel,
    extras_organizations_service.UnknownRole,
    law_sources_service.UnknownJurisdiction,
    law_sources_service.UnknownLawSource,
    law_sources_service.DuplicateLawSource,
    law_sources_service.ListRefused,
)


def add_jurisdiction_tools(server: MCPServer) -> None:
    server.add_tool(
        get_jurisdiction,
        description="A jurisdiction's own fields: government form, governing law, organizations and law sources.",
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
        add_law_source,
        description=(
            "Add one law source to a jurisdiction: where its law is (a charter, a code library) or what a vote chose. "
            "It is recorded as added by you. Returns the jurisdiction's law sources."
        ),
    )
    server.add_tool(
        update_law_source,
        description=(
            "Set one law source's kind and url, named by its id from get_jurisdiction; who listed or added it stays. "
            "Other rows are untouched. "
            "Returns the jurisdiction's law sources."
        ),
    )
    server.add_tool(
        get_law_source_lists,
        description=(
            "The lists saved for a state (two letters, \"ca\"): each one's listed_by, listed_by_url, kind, as_of and "
            "row count. Call it before saving a state's lists: skip one already saved unless asked to recheck it."
        ),
    )
    server.add_tool(
        save_law_source_list,
        description=(
            "Save one list's law sources in one call; settle and save each list before starting the next: the list "
            "(state, kind, listed_by, listed_by_url, as_of, and level when it covers only cities or only counties) "
            "and every place it names. Send each entry's name as the place's own (\"City of Alameda\", not a chapter "
            "heading), and a jurisdiction_ocdid only where you are sure. An entry with no single jurisdiction refuses "
            "the whole call, nothing saved: settle each, by investigating if needed, and send the list again. "
            "Answers with every row added or changed (before and after: check any that look wrong), rows already "
            "present elsewhere, and places the list no longer names, which keep their rows. A list whose page "
            "refuses you (a 403, a challenge) is the user's to fetch: give them its url to open in a browser, ask "
            "them to paste what it shows, and save that. Never work around a refusal."
        ),
    )
    server.add_tool(
        remove_law_source,
        description="Remove one law source, named by its id from get_jurisdiction. Returns the jurisdiction's law sources.",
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


async def add_law_source(jurisdiction_ocdid: str, law_source: LawSourceChange, ctx: Context) -> dict:
    try:
        await law_sources_service.add_law_source(jurisdiction_ocdid, law_source, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return await _law_sources(jurisdiction_ocdid)


async def update_law_source(jurisdiction_ocdid: str, law_source_id: str, law_source: LawSourceChange, ctx: Context) -> dict:
    try:
        await law_sources_service.update_law_source(jurisdiction_ocdid, law_source_id, law_source, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return await _law_sources(jurisdiction_ocdid)


async def get_law_source_lists(state: str) -> dict:
    lists = await law_sources_service.get_law_source_lists(state)
    return {"law_source_lists": [summary.model_dump(mode="json") for summary in lists]}


async def save_law_source_list(law_source_list: LawSourceList, ctx: Context) -> dict:
    try:
        answer = await law_sources_service.save_law_source_list(law_source_list, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return answer.model_dump(mode="json")


async def remove_law_source(jurisdiction_ocdid: str, law_source_id: str, ctx: Context) -> dict:
    try:
        await law_sources_service.remove_law_source(jurisdiction_ocdid, law_source_id, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return await _law_sources(jurisdiction_ocdid)


async def _law_sources(jurisdiction_ocdid: str) -> dict:
    law_sources = await law_sources_service.get_law_sources(jurisdiction_ocdid)
    return {"law_sources": [law_source.model_dump(mode="json") for law_source in law_sources]}
