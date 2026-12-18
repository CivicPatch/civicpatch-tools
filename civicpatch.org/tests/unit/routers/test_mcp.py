"""The MCP server: its tools through an in-process client, and who `/mcp` lets in.

Tools are thin, so these check wiring and shape; what the reads return is tested where the
queries and the comparison are."""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import mcp
import pytest
from fastapi import FastAPI
from mcp.server.mcpserver.exceptions import ToolError
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from lib.supabase_tokens import TokenRejected
from shared.utils.file_limits import MAX_FILE_BYTES, MAX_PARTS
from shared.utils.law_zip import LawZipEntry
from routers import mcp as mcp_router
from routers import mcp_caller
from routers.mcp_jurisdictions import BYTES_PER_MB
from routers import mcp_roster_comparisons as roster_tools
from schemas.common import ApiKeyScope, Identity, UserRole
from schemas.jurisdictions import JurisdictionSearchResult
from schemas.roster_comparisons import (
    ComparedField,
    ComparisonRates,
    FieldFilter,
    IncomingRow,
    PeopleFilter,
    PersonOutcome,
    RejectedReason,
    RejectedRow,
    DraftFinish,
    RosterComparisonCreated,
    RosterComparisonDraft,
    RosterComparisonListPage,
    RosterComparisonRun,
    RosterComparisonSummary,
    RunPeoplePage,
)
from services.roster_comparison import RowsOutsideState, RunNotFound
from shared.schemas import Person

_INSTANCE = "https://civicpatch.test"
_RUN_ID = "11111111-1111-1111-1111-111111111111"
_OCDID = "ocd-jurisdiction/country:us/state:vt/place:barre/government"

_CLIENT_CUT_CHARS = 4000


def _run() -> RosterComparisonRun:
    return RosterComparisonRun(
        id=_RUN_ID, state="vt", level="local", left_out_rows=[], started_by_user_id="u", started_by="maintainer", started_at="2026-10-22T00:00:00+00:00",
        source_columns={}, corrections=[], rates=ComparisonRates(), jurisdictions_not_named=0,
    )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_server_lists_its_tools_and_names_itself_in_the_instructions():
    async with mcp.Client(mcp_router.build_server(_INSTANCE)) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        instructions = client.instructions

    assert tools == {
        "find_jurisdiction",
        "get_required_laws",
        "save_required_laws",
        "get_jurisdiction_people",
        "list_roster_comparisons",
        "get_roster_comparison",
        "get_roster_comparison_jurisdiction",
        "list_roster_comparison_jurisdictions",
        "get_roster_comparison_report",
        "get_roster_comparison_people",
        "start_roster_comparison",
        "add_roster_comparison_rows",
        "finish_roster_comparison",
        "list_jurisdictions",
        "get_jurisdiction",
        "update_jurisdiction",
        "get_laws",
        "save_laws",
        "remove_law",
        "list_blocked_downloads",
        "start_uploads",
        "check_law_manifest",
        "get_next_law_task",
        "list_documents",
        "remove_document",
    }
    assert f"{_INSTANCE}/api/v1/roster-comparisons" in (instructions or "")
    assert "$CIVICPATCH_API_KEY" in (instructions or "")
    assert "Send the file's own values first, without looking anything up" in (instructions or "")
    assert f"settings to allow {_INSTANCE} for your code tool's network" in (instructions or "")
    assert "find_jurisdiction" in (instructions or "")
    assert (instructions or "").index("Once the report is") < 512


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_instructions_send_law_collection_to_the_next_task_before_the_clients_cut():
    async with mcp.Client(mcp_router.build_server(_INSTANCE)) as client:
        instructions = client.instructions or ""

    assert "call get_next_law_task, do its task, call it again" in instructions
    assert len(instructions) < _CLIENT_CUT_CHARS


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_manifest_checks_description_carries_the_steps_fields_and_limits():
    async with mcp.Client(mcp_router.build_server(_INSTANCE)) as client:
        tools = {tool.name: tool.description or "" for tool in (await client.list_tools()).tools}
    steps = tools["check_law_manifest"]

    assert "{" + "max_" not in steps
    assert f"at most {MAX_PARTS}: paths" in steps
    assert f"at most {MAX_FILE_BYTES // BYTES_PER_MB} MB unpacked" in steps
    for field in LawZipEntry.model_fields:
        assert field in steps
    assert "never only its title or heading" in steps
    assert "copied word for word" in steps
    assert "never work around it, and name it to the user" in steps
    assert "Leave out a chapter repealed whole" in steps
    assert steps.index("with its quote, and wait for a yes") < steps.index("Zip the files") < steps.index("start_uploads")
    assert steps.index("run its script at once") < steps.index("list_blocked_downloads")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_guidance_on_reading_a_run_is_on_the_tools_that_read_it():
    async with mcp.Client(mcp_router.build_server(_INSTANCE)) as client:
        tools = {tool.name: tool.description or "" for tool in (await client.list_tools()).tools}

    assert "compared_organizations" in tools["get_roster_comparison"]
    assert "civicpatch has no one there yet" in tools["get_roster_comparison_jurisdiction"]
    assert "jurisdictions_not_named" in tools["list_roster_comparison_jurisdictions"]
    assert "finish_roster_comparison" in tools["start_roster_comparison"]


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_runs_summary_is_the_routes_summary():
    summary = RosterComparisonSummary(
        run=_run(),
        page_url=f"{_INSTANCE}/roster-comparisons/{_RUN_ID}",
        jurisdictions=[],
        organizations=[],
        compared_organizations=[],
        nickname_matches=[],
    )
    with patch.object(roster_tools.roster_comparisons, "get_run_summary", AsyncMock(return_value=summary)) as get:
        result = await roster_tools.get_roster_comparison(_RUN_ID, ["Selectboard"])

    get.assert_awaited_once_with(_RUN_ID, ["Selectboard"])
    assert result == summary.model_dump(mode="json")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_listing_runs_is_the_routes_list_with_its_page_size_capped():
    listed = RosterComparisonListPage(total_items=0, page=1, total_pages=1, data=[])
    with patch.object(roster_tools.roster_comparisons, "list_runs", AsyncMock(return_value=listed)) as list_runs:
        result = await roster_tools.list_roster_comparisons(page=0, per_page=5000)

    list_runs.assert_awaited_once_with(1, roster_tools.RUN_PAGE_LIMIT)
    assert result == listed.model_dump(mode="json")


def _caller() -> Identity:
    return Identity(
        type="user_key", provider="p", provider_user_id="u", email=None, role=UserRole.MAINTAINERS.value, user_id="u-1"
    )


def _ctx(identity) -> SimpleNamespace:
    """What a tool's Context carries: the request the gated `/mcp` route forwarded."""
    state = SimpleNamespace(**{mcp_caller.CALLER_STATE: identity})
    return SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(state=state)))


@pytest.mark.unit
def test_the_caller_is_the_user_the_gate_let_in():
    assert mcp_caller.caller_id(_ctx(_caller())) == _caller().user_id


@pytest.mark.unit
def test_a_request_without_a_caller_is_refused():
    with pytest.raises(PermissionError):
        mcp_caller.caller_id(_ctx(None))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_batch_of_rows_goes_to_the_callers_draft():
    caller = _caller()
    draft = RosterComparisonDraft(id="d", rows=1, expires_at="2026-10-24T00:00:00+00:00")
    row = {"source_row": 2, "jurisdiction_ocdid": "ocd-jurisdiction/x", "name": "Jane Doe"}
    with patch.object(roster_tools.drafts, "add_draft_rows", AsyncMock(return_value=draft)) as add:
        result = await roster_tools.add_roster_comparison_rows("d", [IncomingRow.model_validate(row)], _ctx(caller))

    draft_id, rows, owner = add.await_args.args
    assert (draft_id, [r.name for r in rows], owner) == ("d", ["Jane Doe"], caller.user_id)
    assert result == draft.model_dump(mode="json")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_finishing_is_the_routes_finish_for_the_caller():
    caller = _caller()
    created = RosterComparisonCreated(id=_RUN_ID, page_url="p", rates=ComparisonRates(), markdown="report")
    with patch.object(roster_tools.drafts, "finish_draft", AsyncMock(return_value=created)) as finish:
        result = await roster_tools.finish_roster_comparison("d", [], _ctx(caller))

    finish.assert_awaited_once_with("d", caller.user_id, DraftFinish(corrections=[]))
    assert result["id"] == _RUN_ID


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_refused_batch_reaches_the_agent_with_its_reasons():
    row = IncomingRow.model_validate({"source_row": 560, "jurisdiction_ocdid": "ocd-jurisdiction/x", "name": "Jane Doe"})
    rejected = RejectedRow(source_row=560, jurisdiction_ocdid="ocd-jurisdiction/x", reason=RejectedReason.UNKNOWN_JURISDICTION)
    with patch.object(roster_tools.drafts, "add_draft_rows", AsyncMock(side_effect=RowsOutsideState("vt", [rejected]))):
        with pytest.raises(ToolError, match="rows 560: ocd-jurisdiction/x"):
            await roster_tools.add_roster_comparison_rows("d", [row], _ctx(_caller()))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_bad_header_is_an_error_the_agent_can_read():
    with pytest.raises(ToolError, match="state"):
        await roster_tools.start_roster_comparison("Vermont", {}, _ctx(_caller()))


@pytest.mark.asyncio
@pytest.mark.unit
async def test_an_unknown_run_is_an_error_the_agent_can_read():
    missing = AsyncMock(side_effect=RunNotFound(_RUN_ID))
    with patch.object(roster_tools.roster_comparisons, "get_run_people", missing):
        with pytest.raises(ToolError, match="No roster comparison"):
            await roster_tools.get_roster_comparison_jurisdiction(_RUN_ID, "ocd-jurisdiction/x")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_field_without_a_level_is_an_error_the_agent_can_read():
    with pytest.raises(ToolError, match="field and level go together"):
        await roster_tools.get_roster_comparison_people(_RUN_ID, field=ComparedField.EMAILS)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_people_tool_keeps_page_and_size_in_range():
    page = RunPeoplePage(total_items=0, page=1, total_pages=1, data=[])
    with patch.object(roster_tools.roster_comparisons, "get_run_people_page", AsyncMock(return_value=page)) as get:
        await roster_tools.get_roster_comparison_people(
            _RUN_ID, field=ComparedField.EMAILS, level=FieldFilter.CONFLICT, page=0, per_page=5000
        )

    people_filter = PeopleFilter(field=ComparedField.EMAILS, level=FieldFilter.CONFLICT)
    get.assert_awaited_once_with(_RUN_ID, people_filter, None, 1, roster_tools.PEOPLE_PAGE_LIMIT)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_the_people_tool_lists_one_outcome():
    page = RunPeoplePage(total_items=0, page=1, total_pages=1, data=[])
    with patch.object(roster_tools.roster_comparisons, "get_run_people_page", AsyncMock(return_value=page)) as get:
        await roster_tools.get_roster_comparison_people(_RUN_ID, outcome=PersonOutcome.ONLY_IN_UPLOADED_DATA)

    get.assert_awaited_once_with(_RUN_ID, PeopleFilter(outcome=PersonOutcome.ONLY_IN_UPLOADED_DATA), None, 1, 50)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_people_come_back_as_the_routes_people_model():
    person = Person(id="p1", name="Jane Doe", jurisdiction_ocdid=_OCDID)
    roster = {"data": [person], "page_url": f"{_INSTANCE}/{_OCDID}"}
    with patch.object(mcp_router, "current_roster", AsyncMock(return_value=roster)):
        result = await mcp_router.get_jurisdiction_people(_OCDID)

    assert result == {"page_url": f"{_INSTANCE}/{_OCDID}", "data": [person.model_dump(mode="json")]}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_find_jurisdiction_searches_the_lowercased_state():
    found = JurisdictionSearchResult(jurisdiction_ocdid=_OCDID, level="local", name="Barre")
    with patch.object(mcp_router, "search_in_state", AsyncMock(return_value=(1, [found]))) as search:
        result = await mcp_router.find_jurisdiction("VT", "Barre")

    search.assert_awaited_once_with("vt", "Barre", mcp_router.SEARCH_LIMIT, 0)
    assert result == [found.model_dump(mode="json")]


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_tool_call_is_logged_by_name_and_outcome_without_its_arguments(caplog):
    found = JurisdictionSearchResult(jurisdiction_ocdid=_OCDID, level="local", name="Barre")
    missing = AsyncMock(side_effect=RunNotFound(_RUN_ID))
    with (
        caplog.at_level("INFO", logger=mcp_router.__name__),
        patch.object(mcp_router, "search_in_state", AsyncMock(return_value=(1, [found]))),
        patch.object(roster_tools.roster_comparisons, "get_run_summary", missing),
    ):
        async with mcp.Client(mcp_router.build_server(_INSTANCE)) as client:
            await client.call_tool("find_jurisdiction", {"state": "vt", "name": "Barre"})
            await client.call_tool("get_roster_comparison", {"run_id": _RUN_ID})

    lines = [record.getMessage() for record in caplog.records if record.name == mcp_router.__name__]
    assert [line.split(" ms=")[0] for line in lines] == ["mcp tool=find_jurisdiction", "mcp tool=get_roster_comparison"]
    assert lines[0].endswith("outcome=ok")
    assert lines[1].endswith("outcome=error")
    assert not any("Barre" in line for line in lines)


@pytest.mark.asyncio
@pytest.mark.unit
async def test_a_tool_call_that_raises_is_logged_as_raised_and_still_raises(caplog):
    ctx = SimpleNamespace(method=mcp_router.TOOL_CALL_METHOD, params={"name": "get_roster_comparison"})

    with caplog.at_level("INFO", logger=mcp_router.__name__), pytest.raises(RuntimeError):
        await mcp_router.log_tool_call(ctx, AsyncMock(side_effect=RuntimeError("boom")))

    assert caplog.records[-1].getMessage().endswith("outcome=raised")


# ── the real path: gated route → SDK app (host check, session manager) ───────

_TESTSERVER = "http://testserver"  # TestClient's host, so the SDK's host check passes
_MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Authorization": "Bearer cp_key"}


def _real_mcp_client() -> TestClient:
    server = mcp_router.build_server(_TESTSERVER)
    mcp_app = mcp_router.build_asgi_app(server, _TESTSERVER, [])

    @asynccontextmanager
    async def lifespan(_app):
        async with server.session_manager.run():
            yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(mcp_router.get_router(mcp_app))
    return TestClient(app)


def _rpc(method: str, request_id: int, params: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}


@pytest.mark.unit
def test_a_maintainer_lists_the_tools_over_http():
    initialize = _rpc("initialize", 1, {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    })
    with _key_lookup(_user(UserRole.MAINTAINERS)), _real_mcp_client() as client:
        assert client.post("/mcp", json=initialize, headers=_MCP_HEADERS).status_code == 200
        listed = client.post("/mcp", json=_rpc("tools/list", 2), headers=_MCP_HEADERS)

    assert listed.status_code == 200
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert "get_roster_comparison" in names


@pytest.mark.unit
def test_a_request_for_another_host_is_refused_by_the_sdk():
    with _key_lookup(_user(UserRole.MAINTAINERS)), _real_mcp_client() as client:
        response = client.post("/mcp", json=_rpc("tools/list", 1), headers={**_MCP_HEADERS, "Host": "evil.example"})

    assert response.status_code in (400, 421)


@pytest.mark.unit
def test_allowed_hosts_are_ours_and_local_dev():
    assert mcp_router.allowed_hosts("https://civicpatch.org", []) == ["civicpatch.org", "localhost:*", "127.0.0.1:*"]


@pytest.mark.unit
def test_allowed_hosts_add_configured_extras():
    hosts = mcp_router.allowed_hosts("http://localhost:8000", ["devbox.example.ts.net:8443"])

    assert hosts[-1] == "devbox.example.ts.net:8443"


# ── who /mcp lets in: the real `get_user` → `require_route_access`, only the key lookup mocked ──

async def _inner_app(scope, receive, send):
    await PlainTextResponse("through")(scope, receive, send)


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(mcp_router.get_router(_inner_app))
    return TestClient(app)


async def _echo_caller(scope, receive, send):
    caller = getattr(Request(scope).state, mcp_caller.CALLER_STATE)
    await PlainTextResponse(caller.user_id)(scope, receive, send)


def _user(role: UserRole) -> dict:
    return {
        "provider": "p",
        "provider_user_id": "u",
        "email": None,
        "role": role.value,
        "id": "u-1",
        "key_scope": ApiKeyScope.FULL.value,
        "key_id": 1,
    }


def _key_lookup(user: dict | None):
    return patch("lib.auth.database.get_user_by_api_key", AsyncMock(return_value=user))


@pytest.fixture(autouse=True)
def _no_last_used_write():
    with patch("lib.auth.database.touch_api_key", new_callable=AsyncMock):
        yield


@pytest.mark.unit
def test_a_client_sending_nothing_is_told_where_to_sign_in():
    response = _client().post("/mcp", headers={"Host": "devbox.test:8443", "X-Forwarded-Proto": "https"})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == (
        'Bearer resource_metadata="https://devbox.test:8443/.well-known/oauth-protected-resource"'
    )


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"])
def test_the_protected_resource_names_supabase_as_where_to_sign_in(path: str):
    with (
        patch.object(mcp_router.environment, "get_env_vars", return_value={"SUPABASE_URL": "http://sb"}),
        patch.object(mcp_router, "fetch_issuer", AsyncMock(return_value="https://devbox.test:8443/auth/v1")) as issuer,
    ):
        response = _client().get(path, headers={"Host": "devbox.test:8443", "X-Forwarded-Proto": "https"})

    assert response.json() == {
        "resource": "https://devbox.test:8443/mcp",
        "authorization_servers": ["https://devbox.test:8443/auth/v1"],
        "bearer_methods_supported": ["header"],
    }
    issuer.assert_awaited_once_with("http://sb")


@pytest.mark.unit
def test_an_unknown_or_revoked_key_is_told_it_is_invalid():
    with _key_lookup(None):
        response = _client().post("/mcp", headers={"Authorization": "Bearer cp_nope", "Host": "devbox.test"})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == (
        'Bearer error="invalid_token", resource_metadata="http://devbox.test/.well-known/oauth-protected-resource"'
    )


@pytest.mark.unit
def test_an_expired_token_is_told_it_is_invalid_so_the_client_refreshes():
    with (
        patch("lib.auth.environment.get_env_vars", return_value={"SUPABASE_URL": "http://sb"}),
        patch("lib.auth.verify_supabase_token", new=AsyncMock(side_effect=TokenRejected("Signature has expired"))) as verify,
    ):
        response = _client().post("/mcp", headers={"Authorization": "Bearer a.b.c"})

    verify.assert_awaited_once()
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith('Bearer error="invalid_token"')


@pytest.mark.unit
def test_a_contributors_key_is_403():
    with _key_lookup(_user(UserRole.CONTRIBUTORS)):
        response = _client().post("/mcp", headers={"Authorization": "Bearer cp_key"})

    assert response.status_code == 403


@pytest.mark.unit
@pytest.mark.parametrize("authorization", ["Bearer cp_key", "cp_key"])
def test_a_maintainers_key_reaches_the_mcp_app_bare_or_bearer(authorization: str):
    with _key_lookup(_user(UserRole.MAINTAINERS)) as lookup:
        response = _client().post("/mcp", headers={"Authorization": authorization})

    assert (response.status_code, response.text) == (200, "through")
    lookup.assert_awaited_once_with("cp_key")


@pytest.mark.unit
def test_the_gate_leaves_the_checked_caller_on_the_request_for_the_tools():
    app = FastAPI()
    app.include_router(mcp_router.get_router(_echo_caller))
    with _key_lookup(_user(UserRole.MAINTAINERS)):
        response = TestClient(app).post("/mcp", headers={"Authorization": "Bearer k"})

    assert (response.status_code, response.text) == (200, "u-1")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_finishing_passes_the_corrections_made_while_sending():
    caller = _caller()
    created = RosterComparisonCreated(id=_RUN_ID, page_url="p", rates=ComparisonRates(), markdown="report")
    with patch.object(roster_tools.drafts, "finish_draft", AsyncMock(return_value=created)) as finish:
        await roster_tools.finish_roster_comparison("d", ["row 9: Montpellier to Montpelier"], _ctx(caller), [4])

    finish.assert_awaited_once_with(
        "d", caller.user_id, DraftFinish(corrections=["row 9: Montpellier to Montpelier"], left_out_rows=[4])
    )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_listing_a_states_jurisdictions_is_the_search_with_no_query_paged():
    result = JurisdictionSearchResult(jurisdiction_ocdid="ocd-jurisdiction/x", level="local", name="Barre")
    with patch.object(mcp_router, "search_in_state", AsyncMock(return_value=(291, [result]))) as search:
        page = await mcp_router.list_jurisdictions("VT", page=2)

    size = mcp_router.LIST_PAGE_SIZE
    search.assert_awaited_once_with("vt", "", size, size)
    assert page["total_items"] == 291
    assert page["data"][0]["name"] == "Barre"


@pytest.mark.unit
@pytest.mark.parametrize("path", mcp_router.AUTHORIZATION_SERVER_PATHS)
def test_supabases_discovery_document_is_served_where_chatgpt_looks(path: str):
    document = {"issuer": "https://devbox.test/auth/v1", "registration_endpoint": "https://devbox.test/auth/v1/oauth/clients/register"}
    with (
        patch.object(mcp_router.environment, "get_env_vars", return_value={"SUPABASE_URL": "http://sb"}),
        patch.object(mcp_router, "fetch_authorization_server_metadata", AsyncMock(return_value=document)),
    ):
        response = _client().get(path)

    assert (response.status_code, response.json()) == (200, document)
