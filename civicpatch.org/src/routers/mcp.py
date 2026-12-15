"""civicpatch as a remote MCP server at `/mcp`: tools each calling the same function
as its `/api/v1/` route. Uploading is `curl`, not a tool, so the rows never pass through the chat."""

import logging
import time
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Security
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp, Receive, Scope, Send

import environment
from lib.auth import API_COOKIE, API_HEADER, get_optional_user, require_route_access
from lib.supabase_tokens import fetch_authorization_server_metadata, fetch_issuer
from routers.api.jurisdictions import MAX_SEARCH_LIMIT, search_in_state
from routers.api.people import current_roster
from routers.mcp_caller import CALLER_STATE
from routers.mcp_instructions import INSTRUCTIONS
from routers.mcp_jurisdictions import add_jurisdiction_tools
from routers.mcp_roster_comparisons import add_roster_comparison_tools
from schemas.common import AgentKey, Identity, RouteCategory, UserRole
from schemas.pagination import paginated_response, pagination_offset
from schemas.roster_comparisons import MAX_ROWS_PER_BATCH
from shared.utils.file_limits import MAX_FILE_BYTES, MAX_PARTS

logger = logging.getLogger(__name__)

MCP_PATH = "/mcp"
TOOL_CALL_METHOD = "tools/call"
WIRE_IS_ERROR = "isError"
PROTECTED_RESOURCE_PATH = "/.well-known/oauth-protected-resource"
# ChatGPT looks for the authorization server's document on the MCP server's own origin, whatever the
# protected resource names; each path serves Supabase's, unchanged.
AUTHORIZATION_SERVER_PATHS = [
    "/.well-known/oauth-authorization-server",
    f"/.well-known/oauth-authorization-server{MCP_PATH}",
    f"{MCP_PATH}/.well-known/oauth-authorization-server",
    "/.well-known/openid-configuration",
    f"/.well-known/openid-configuration{MCP_PATH}",
    f"{MCP_PATH}/.well-known/openid-configuration",
]
SEARCH_LIMIT = 10
BYTES_PER_MB = 1024 * 1024
LIST_PAGE_SIZE = MAX_SEARCH_LIMIT


def build_server(instance_url: str) -> MCPServer:
    instructions = (
        INSTRUCTIONS.replace("{instance_url}", instance_url.rstrip("/"))
        .replace("{batch}", str(MAX_ROWS_PER_BATCH))
        .replace("{max_parts}", str(MAX_PARTS))
        .replace("{max_mb}", str(MAX_FILE_BYTES // BYTES_PER_MB))
    )
    server = MCPServer(name="civicpatch", instructions=instructions, middleware=[log_tool_call])
    server.add_tool(
        find_jurisdiction,
        description=f"Up to {SEARCH_LIMIT} local jurisdictions in a state whose name is closest, with their ocdids.",
    )
    server.add_tool(
        list_jurisdictions,
        description=f"Every local jurisdiction in a state with its ocdid, ordered by ocdid, {LIST_PAGE_SIZE} a page.",
    )
    server.add_tool(get_jurisdiction_people, description="A jurisdiction's current officials (open memberships) and its civicpatch page.")
    add_roster_comparison_tools(server)
    add_jurisdiction_tools(server)
    return server


async def log_tool_call(ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
    """Each tool call's name, duration and outcome. Never its arguments: rows carry contact data."""
    if ctx.method != TOOL_CALL_METHOD:
        return await call_next(ctx)
    name = ctx.params.get("name") if ctx.params else None
    started = time.monotonic()
    outcome = "raised"
    try:
        result = await call_next(ctx)
        outcome = _tool_outcome(result)
        return result
    finally:
        elapsed_ms = (time.monotonic() - started) * 1000
        logger.info("mcp tool=%s ms=%d outcome=%s", name, elapsed_ms, outcome)


def _tool_outcome(result: HandlerResult) -> str:
    # Middleware sees the result already shaped for the wire: a dict, not CallToolResult.
    if isinstance(result, dict) and result.get(WIRE_IS_ERROR):
        return "error"
    return "ok"


async def find_jurisdiction(state: str, name: str) -> list[dict]:
    """`state` is the two-letter code, lowercase."""
    _, results = await search_in_state(state.lower(), name, SEARCH_LIMIT, 0)
    return [result.model_dump(mode="json") for result in results]


async def list_jurisdictions(state: str, page: int = 1) -> dict:
    """The same as GET /api/v1/jurisdictions/search with a state and no query."""
    page = max(page, 1)
    total, results = await search_in_state(state.lower(), "", LIST_PAGE_SIZE, pagination_offset(page, LIST_PAGE_SIZE))
    return paginated_response(total, page, LIST_PAGE_SIZE, [result.model_dump(mode="json") for result in results])


async def get_jurisdiction_people(jurisdiction_ocdid: str) -> dict:
    people = await current_roster(jurisdiction_ocdid)
    return {"page_url": people["page_url"], "data": [p.model_dump(mode="json") for p in people["data"]]}


def allowed_hosts(instance_url: str, extra_hosts: list[str]) -> list[str]:
    """The SDK refuses any other Host header (DNS-rebinding guard): ours, local dev, and any
    configured extras (a dev tunnel)."""
    return [urlparse(instance_url).netloc, "localhost:*", "127.0.0.1:*", *extra_hosts]


def build_asgi_app(server: MCPServer, instance_url: str, extra_hosts: list[str]) -> ASGIApp:
    return server.streamable_http_app(
        streamable_http_path=MCP_PATH,
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=allowed_hosts(instance_url, extra_hosts)
        ),
    )


class ForwardToMcp(Response):
    """Hands the request, untouched, to the MCP app once the route's gate has passed."""

    def __init__(self, mcp_app: ASGIApp):
        super().__init__()
        self.mcp_app = mcp_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.mcp_app(scope, receive, send)


def public_origin(request: Request) -> str:
    """The address the client used; behind a tunnel or proxy, from its forwarded headers."""
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    return f"{scheme}://{host}"


async def challenge_unidentified(
    request: Request,
    identity: Identity | None = Depends(get_optional_user),
    authorization: str | None = Security(API_HEADER),
    cookie: str | None = Security(API_COOKIE),
) -> None:
    """A request with no caller is told where to sign in (RFC 9728); a refused credential is also told it
    is invalid (RFC 6750), which makes an OAuth client refresh an expired token."""
    if identity is not None:
        return
    metadata = f'resource_metadata="{public_origin(request)}{PROTECTED_RESOURCE_PATH}"'
    challenge = f'Bearer error="invalid_token", {metadata}' if authorization or cookie else f"Bearer {metadata}"
    raise HTTPException(
        status_code=401,
        detail="Sign in, or send an API key",
        headers={"WWW-Authenticate": challenge},
    )


def get_router(mcp_app: ASGIApp) -> APIRouter:
    """A FastAPI route, so `/mcp` is gated by `require_route_access` like every other route."""
    router = APIRouter()

    @router.get(PROTECTED_RESOURCE_PATH, include_in_schema=False)
    @router.get(f"{PROTECTED_RESOURCE_PATH}{MCP_PATH}", include_in_schema=False)
    async def protected_resource_endpoint(
        request: Request, _: Identity | None = Depends(require_route_access(RouteCategory.PUBLIC))
    ) -> dict:
        """Where an MCP client signs in: Supabase's OAuth server, whose tokens /mcp accepts."""
        supabase_url = environment.supabase_url()
        return {
            "resource": f"{public_origin(request)}{MCP_PATH}",
            "authorization_servers": [await fetch_issuer(supabase_url)],
            "bearer_methods_supported": ["header"],
        }

    async def authorization_server_endpoint(
        _: Identity | None = Depends(require_route_access(RouteCategory.PUBLIC)),
    ) -> dict:
        """Supabase's OAuth discovery document, for clients that look for it here."""
        return await fetch_authorization_server_metadata(environment.supabase_url())

    for path in AUTHORIZATION_SERVER_PATHS:
        router.add_api_route(path, authorization_server_endpoint, methods=["GET"], include_in_schema=False)

    @router.api_route(MCP_PATH, methods=["GET", "POST", "DELETE"], include_in_schema=False)
    async def mcp_endpoint(
        request: Request,
        _: None = Depends(challenge_unidentified),
        identity: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, agent_key=AgentKey.ACCEPTED)
        ),
    ) -> Response:
        # The tools read the caller from here: the gate has already checked them.
        setattr(request.state, CALLER_STATE, identity)
        return ForwardToMcp(mcp_app)

    return router
