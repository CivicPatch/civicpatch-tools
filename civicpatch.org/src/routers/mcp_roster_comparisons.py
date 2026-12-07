"""The roster comparison tools: each calls the same service as its `/api/v1/roster-comparisons` route."""

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

import services.roster_comparison as roster_comparisons
import services.roster_comparison_drafts as drafts
from routers.mcp_caller import caller_id
from schemas.roster_comparisons import (
    MAX_ROWS_PER_BATCH,
    ComparedField,
    DraftFinish,
    DraftRows,
    FieldFilter,
    IncomingRow,
    PeopleFilter,
    PersonOutcome,
    RosterComparisonHeader,
)
from shared.schemas import JurisdictionLevel

PEOPLE_PAGE_LIMIT = 200
RUN_PAGE_LIMIT = 100
# Raised as a ToolError so the agent reads why; the SDK hides any other exception's message.
AGENT_REFUSALS = (
    ValidationError,
    roster_comparisons.RunNotFound,
    roster_comparisons.RowsOutsideState,
    drafts.DraftNotFound,
    drafts.DraftTooLarge,
    drafts.DraftIsEmpty,
)


def add_roster_comparison_tools(server: MCPServer) -> None:
    server.add_tool(list_roster_comparisons, description="Saved comparisons, newest first, each with its page_url.")
    server.add_tool(
        get_roster_comparison,
        description=(
            "A saved comparison: state rates, then jurisdictions, most unmatched first, then the organizations "
            "of civicpatch's people with their matched counts. Counts compare only compared_organizations: by "
            "default every one the user's file matched someone in. civicpatch's other people are "
            "only_in_civicpatch_not_compared, outside the score. Say which were compared. If the user says their "
            "file covers others, or fewer, pass organizations."
        ),
    )
    server.add_tool(
        get_roster_comparison_report,
        description="A saved comparison as Markdown, from its saved counts: give it to the user as it is.",
    )
    server.add_tool(
        get_roster_comparison_jurisdiction,
        description=(
            "One jurisdiction's compared people in a saved comparison. If its matched, possible_match, "
            "only_in_civicpatch and only_in_civicpatch_not_compared are all 0, civicpatch has no one there yet: "
            "say so, rather than that the user's data disagrees."
        ),
    )
    server.add_tool(
        list_roster_comparison_jurisdictions,
        description=(
            "A saved comparison's jurisdictions and its state's others (not compared), by name. compared=false lists "
            "the state's jurisdictions at the run's level with no rows in the file, the ones jurisdictions_not_named counts."
        ),
    )
    server.add_tool(
        get_roster_comparison_people,
        description=(
            "A saved comparison's people across every jurisdiction, paged: those with one outcome "
            "(e.g. only_in_uploaded_data), or the matched people behind a field's conflict or "
            "one_side_has_more count (field and level together). Use it for everyone with one outcome across "
            "the state, such as everyone only in the user's file."
        ),
    )
    server.add_tool(
        start_roster_comparison,
        description=(
            "Start an upload sent in batches, only when curl can't reach civicpatch: this sends every row through "
            "the conversation. Takes state, level and source_columns, and returns a draft id. Then "
            "add_roster_comparison_rows, then finish_roster_comparison."
        ),
    )
    server.add_tool(
        add_roster_comparison_rows,
        description=(
            f"Add up to {MAX_ROWS_PER_BATCH} converted rows to a draft. Call again for the next batch. "
            "Safe to resend a batch: a row identical to one already in the draft replaces it."
        ),
    )
    server.add_tool(
        finish_roster_comparison,
        description=(
            "Compare a draft's rows with civicpatch and keep the run. Returns its id, page_url, rates and report markdown. "
            "corrections: everything you changed, citing row numbers. left_out_rows: row numbers the user agreed to leave out."
        ),
    )


async def list_roster_comparisons(page: int = 1, per_page: int = 20) -> dict:
    page_of_runs = await roster_comparisons.list_runs(max(page, 1), max(1, min(per_page, RUN_PAGE_LIMIT)))
    return page_of_runs.model_dump(mode="json")


async def get_roster_comparison(run_id: str, organizations: list[str] | None = None) -> dict:
    """`organizations`: the ones to compare; left out, every one with a match."""
    try:
        return (await roster_comparisons.get_run_summary(run_id, organizations)).model_dump(mode="json")
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error


async def get_roster_comparison_report(run_id: str, organizations: list[str] | None = None) -> dict:
    """`organizations`: the ones to compare; left out, every one with a match."""
    try:
        return (await roster_comparisons.get_run_report(run_id, organizations)).model_dump(mode="json")
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error


async def list_roster_comparison_jurisdictions(run_id: str, compared: bool | None = None) -> list[dict]:
    """`compared`: true for those the uploaded data has rows for, false for the state's others."""
    try:
        jurisdictions = await roster_comparisons.get_run_jurisdictions(run_id, compared)
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return [jurisdiction.model_dump(mode="json") for jurisdiction in jurisdictions]


async def get_roster_comparison_jurisdiction(
    run_id: str, jurisdiction_ocdid: str, organizations: list[str] | None = None
) -> list[dict]:
    try:
        people = await roster_comparisons.get_run_people(run_id, jurisdiction_ocdid, organizations)
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return [person.model_dump(mode="json") for person in people]


async def get_roster_comparison_people(
    run_id: str,
    outcome: PersonOutcome | None = None,
    field: ComparedField | None = None,
    level: FieldFilter | None = None,
    organizations: list[str] | None = None,
    page: int = 1,
    per_page: int = 50,
) -> dict:
    try:
        people_filter = PeopleFilter(outcome=outcome, field=field, level=level)
        page_of_people = await roster_comparisons.get_run_people_page(
            run_id, people_filter, organizations, max(page, 1), max(1, min(per_page, PEOPLE_PAGE_LIMIT))
        )
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return page_of_people.model_dump(mode="json")


async def start_roster_comparison(
    state: str, source_columns: dict[str, list[str]], ctx: Context, level: JurisdictionLevel = JurisdictionLevel.LOCAL
) -> dict:
    try:
        header = RosterComparisonHeader(state=state, level=level, source_columns=source_columns)
        return (await drafts.start_draft(header, caller_id(ctx))).model_dump(mode="json")
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error


async def add_roster_comparison_rows(draft_id: str, rows: list[IncomingRow], ctx: Context) -> dict:
    try:
        batch = DraftRows(rows=rows)
        return (await drafts.add_draft_rows(draft_id, batch.rows, caller_id(ctx))).model_dump(mode="json")
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error


async def finish_roster_comparison(
    draft_id: str, corrections: list[str], ctx: Context, left_out_rows: list[int] | None = None
) -> dict:
    try:
        finish = DraftFinish(corrections=corrections, left_out_rows=left_out_rows or [])
        return (await drafts.finish_draft(draft_id, caller_id(ctx), finish)).model_dump(mode="json")
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
