"""Who called an MCP tool: the user the `/mcp` gate let in."""

from mcp.server.mcpserver import Context

from schemas.common import Identity, UserRole, has_at_least

CALLER_STATE = "civicpatch_caller"


def _caller(ctx: Context) -> tuple[str, str | None]:
    """The caller's user id and role."""
    request = ctx.request_context.request
    identity: Identity | None = getattr(getattr(request, "state", None), CALLER_STATE, None)
    if identity is None or not identity.user_id:
        raise PermissionError("No signed-in user on this request.")
    return identity.user_id, identity.role


def caller_id(ctx: Context) -> str:
    """The user the `/mcp` gate let in, as the route left them on the request."""
    user_id, _role = _caller(ctx)
    return user_id


def maintainer_id(ctx: Context) -> str:
    """The caller for a write: the gate's bar is checked again so a looser `/mcp` never loosens writes."""
    user_id, role = _caller(ctx)
    if not has_at_least(role, UserRole.MAINTAINERS):
        raise PermissionError("Only a maintainer may edit a jurisdiction.")
    return user_id
