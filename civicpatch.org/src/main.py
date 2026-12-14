import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

import environment

import lib.pubsub as pubsub_service
import routers.api.admin as api_admin_router
import routers.api.api_keys as api_keys_router
import routers.api.connected_apps as connected_apps_router
import routers.api.blog as api_blog_router
import routers.api.activity as api_activity_router
import routers.activity_feed as activity_feed_router
import routers.law_pages as law_pages_router
import routers.api.coverage as api_coverage_router
import routers.api.data as api_data_router
import routers.api.elections as api_elections_router
import routers.api.jurisdictions as api_jurisdictions_router
import routers.api.collector_runs as api_collector_runs_router
import routers.api.documents as api_documents_router
import routers.api.law_versions as api_law_versions_router
import routers.api.laws as api_laws_router
import routers.api.leaderboard as api_leaderboard_router
import routers.api.claims as api_claims_router
import routers.api.memberships as api_memberships_router
import routers.api.people as api_people_router
import routers.api.changeset_summaries as api_changeset_summaries_router
import routers.api.pipeline_run_summaries as api_pipeline_run_summaries_router
import routers.api.imports as api_imports_router
import routers.api.organizations as api_organizations_router
import routers.api.posts as api_posts_router
import routers.api.pipeline_runs as api_pipeline_runs_router
import routers.api.pipeline_progress as api_pipeline_progress_router
import routers.api.review_actions as api_review_actions_router
import routers.api.review_cards as api_review_cards_router
import routers.api.review_sessions as api_review_sessions_router
import routers.api.roles as api_roles_router
import routers.api.roster_comparisons as api_roster_comparisons_router
import routers.api.pipeline_settings as api_pipeline_settings_router
import routers.api.summary as api_summary_router
import routers.api.user as api_user_router
import routers.webhooks.blog_sync as blog_sync_webhook_router
import routers.webhooks.github as github_webhook_router
import routers.mcp as mcp_router
import routers.oauth_consent as oauth_consent_router
import services.collector_runs as collector_runs_service
from database.database import (
    close_pool,
    get_pool,
)
from fastapi import (
    Depends,
    FastAPI,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from lib.body_limit import PathBodyLimit
from lib.request_timing import RequestTiming
from fastapi.security import APIKeyHeader
from fastapi.templating import Jinja2Templates
from frontend.static import HashedAssetStaticFiles
from frontend.vite import vite_asset, vite_css
from lib.auth import get_optional_person, get_ws_user, require_route_access
from lib.supabase_auth import create_supabase_admin_client, create_supabase_client
from routers.frontend import get_router as frontend_router, register_page_redirects
from routers.sso import get_router as auth_router
from schemas.common import Identity, RouteCategory, ServiceKey
from schemas.ws import SubscribeMessage

# Set up logger at the top of your file
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

from fastapi import Request as FastAPIRequest
from starlette.datastructures import URL


# Hack to get url_for to generate https URLs when behind a proxy that terminates SSL
def url_for(request: FastAPIRequest, name: str) -> URL:
    url = request.url_for(name)
    if request.scope.get("scheme") == "https":
        url = url.replace(scheme="https")
    return url


# Ref: https://github.com/tomasvotava/fastapi-sso/blob/master/docs/how-to-guides/use-with-fastapi-security.md

is_production = os.getenv("APP_ENVIRONMENT", "").lower() == "production"

api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


_instance_url = environment.instance_url()
mcp_server = mcp_router.build_server(_instance_url)
# Built before the lifespan runs: `session_manager` only exists once the app has been.
mcp_app = mcp_router.build_asgi_app(mcp_server, _instance_url, environment.mcp_allowed_hosts())


@asynccontextmanager
async def lifespan(app):
    await get_pool()
    app.state.supabase = await create_supabase_client()
    # Held separately from app.state.supabase to keep auth.admin.* calls isolated
    # from user sign-in flows. See supabase-py issue #1143.
    app.state.supabase_admin = await create_supabase_admin_client()
    async with mcp_server.session_manager.run():
        yield
    for client in (app.state.supabase, app.state.supabase_admin):
        try:
            await client.auth.close()
        except Exception:
            pass
    await close_pool()


app = FastAPI(
    title="CivicPatch API",
    description="A starter FastAPI application for CRUD operations.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount(
    "/frontend", HashedAssetStaticFiles(directory="src/frontend"), name="frontend"
)

templates = Jinja2Templates(directory="src/frontend/templates")

templates.env.globals["vite_asset"] = lambda path: vite_asset(path, is_production)
templates.env.globals["vite_css"] = lambda path: vite_css(path, is_production)
templates.env.globals["is_production"] = is_production
# JSON-encoded, not interpolated as a bare string: Jinja's autoescape HTML-escapes for an
# HTML/attribute context, not a JS one, so `"` inside the value would corrupt the script
# rather than break it. json.dumps produces a valid JS literal directly; escaping `<` stops
# a value that happened to contain "</script>" from closing the tag early.
templates.env.globals["env_json"] = json.dumps(
    {"FRIENDLY_STORAGE_HOST": environment.get_env_vars()["FRIENDLY_STORAGE_HOST"]}
).replace("<", "\\u003c")

if is_production:
    allowed_origins = [
        "https://civicpatch.org",
        "https://staging.civicpatch.org",
    ]
else:
    allowed_origins = [
        "http://localhost:8000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_headers=["*"],
)
app.add_middleware(
    PathBodyLimit,
    path=api_roster_comparisons_router.UPLOAD_PATH,
    max_body_size=api_roster_comparisons_router.MAX_UPLOAD_BYTES,
)
app.add_middleware(
    PathBodyLimit,
    path=api_documents_router.LIMITED_PATH,
    max_body_size=api_documents_router.MAX_UPLOAD_BYTES,
)
app.add_middleware(
    PathBodyLimit,
    path=api_documents_router.LINKS_PATH,
    max_body_size=api_documents_router.MAX_UPLOAD_BYTES,
)
# Added last, so it is outermost and its timing covers the other middleware.
app.add_middleware(RequestTiming)

app.include_router(
    api_admin_router.get_router(),
    prefix="/api/admin",
    tags=["admin"],
)
app.include_router(
    api_jurisdictions_router.get_router(),
    prefix="/api/v1/jurisdictions",
    tags=["jurisdictions"],
    dependencies=[
        Depends(require_route_access(RouteCategory.PUBLIC))
    ],  # public route for now
)

# Private: law versions are read by the team and the collectors' service key, never the public,
# and kept out of the public API docs. Ahead of the pipeline runs routers so its literal paths win.
app.include_router(
    api_law_versions_router.get_router(),
    prefix="/api/v1",
    tags=["jurisdictions"],
    dependencies=[Depends(require_route_access(RouteCategory.TEAM_REQUIRED, service_key=ServiceKey.ACCEPTED))],
    include_in_schema=False,
)

# Each route gates itself: maintainers only, refusing the service key.
app.include_router(api_laws_router.get_router(), prefix="/api/v1", tags=["jurisdictions"])
# Each route gates itself: maintainers add and remove documents; only the service key reads a file back.
app.include_router(api_documents_router.get_router(), prefix="/api/v1", tags=["jurisdictions"])

app.include_router(
    api_people_router.get_router(),
    prefix="/api/v1/people",
    tags=["people"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

# One mount per collector kind, ahead of the scrape's router: the literal paths must win over
# `/{pipeline_run_id}/...`. Gated here as well as per route (admins start, the service key
# claims), so no route is ever open.
for collector_kind in collector_runs_service.CANDIDATES:
    app.include_router(
        api_collector_runs_router.get_router(collector_kind),
        prefix=f"/api/v1/pipeline_runs/{collector_kind}",
        tags=["pipeline_runs"],
        dependencies=[Depends(require_route_access(RouteCategory.AUTHENTICATED, service_key=ServiceKey.ACCEPTED))],
        include_in_schema=False,
    )

# Ahead of the pipeline runs router so its literal paths win; undocumented like that router's.
app.include_router(
    api_pipeline_progress_router.get_router(),
    prefix="/api/v1/pipeline_runs",
    tags=["pipeline_runs"],
    dependencies=[Depends(require_route_access(RouteCategory.AUTHENTICATED))],
    include_in_schema=False,
)

app.include_router(
    api_pipeline_runs_router.get_router(api_key_header),
    prefix="/api/v1/pipeline_runs",
    tags=["pipeline_runs"],
    # Takes the key so the pipeline can reach its runs; every route here gates itself, and
    # each refuses the key unless it is SERVICE or opts in.
    dependencies=[
        Depends(
            require_route_access(RouteCategory.AUTHENTICATED, service_key=ServiceKey.ACCEPTED)
        )
    ],
    include_in_schema=False,
)

# Two routers, one prefix: reading a card and acting on one are the same surface to the
# frontend, and are separate files because a read that can only 404 and a write that publishes
# to open-data fail in very different ways.
app.include_router(
    api_review_cards_router.get_router(api_key_header),
    prefix="/api/v1/reviews",
    tags=["review"],
    # Dependencies set within router
    include_in_schema=False,
)

app.include_router(
    api_review_actions_router.get_router(api_key_header),
    prefix="/api/v1/reviews",
    tags=["review"],
    # Dependencies set within router
    include_in_schema=False,
)

# Seating a person. Always a transition — landing on a different post closes the old
# membership and opens a new one, so membership history survives.
app.include_router(
    api_claims_router.get_router(),
    prefix="/api/v1/claims",
    tags=["claims"],
    include_in_schema=False,
)

app.include_router(
    api_memberships_router.get_router(),
    prefix="/api/v1/memberships",
    tags=["memberships"],
)

# Every body in a jurisdiction with its posts.
app.include_router(
    api_posts_router.get_router(),
    prefix="/api/v1/posts",
    tags=["posts"],
    include_in_schema=False,
)

# Create/edit/delete a jurisdiction's non-default bodies (Council, School Board).
app.include_router(
    api_organizations_router.get_router(),
    prefix="/api/v1/organizations",
    tags=["organizations"],
)

# Curated-sheet imports: start one, watch it, release a stuck lock.
app.include_router(
    api_imports_router.get_router(),
    prefix="/api/v1/imports",
    tags=["imports"],
    include_in_schema=False,
)

# Changeset activity across every state: the per-state rows, the calendar bands, and the
# localities behind each bucket. MAINTAINERS and up; the router carries its own dependency.
app.include_router(
    api_changeset_summaries_router.get_router(),
    prefix="/api/v1/changeset_summaries",
    tags=["changeset_summaries"],
    include_in_schema=False,
)

app.include_router(
    api_pipeline_run_summaries_router.get_router(),
    prefix="/api/v1/pipeline_run_summaries",
    tags=["pipeline_run_summaries"],
    include_in_schema=False,
)

# An agent's upload of a state's officials, compared with civicpatch's roster and kept as a run.
# MAINTAINERS and up; the router carries its own dependency.
app.include_router(
    api_roster_comparisons_router.get_router(),
    prefix=api_roster_comparisons_router.UPLOAD_PATH,
    tags=["roster-comparisons"],
)

# Allow you to create your api keys
# Mostly for civicpatch users who need to contribute data
app.include_router(
    api_keys_router.get_router(),
    prefix="/api/v1/api_keys",
    tags=["api_keys"],
    dependencies=[
        Depends(require_route_access(RouteCategory.AUTHENTICATED))
    ],
)

app.include_router(
    connected_apps_router.get_router(),
    prefix="/api/v1/connected-apps",
    tags=["connected-apps"],
)

app.include_router(
    api_data_router.get_router(),
    prefix="/api/v1/data",
    tags=["data"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

app.include_router(
    api_pipeline_settings_router.get_router(),
    prefix="/api/v1/pipeline_settings",
    tags=["pipeline_settings"],
    include_in_schema=False,
)

app.include_router(
    api_roles_router.get_router(),
    prefix="/api/v1/roles",
    tags=["roles"],
    # Public: see README's Permissions.
)

app.include_router(
    api_activity_router.get_router(),
    prefix="/api/v1/activities",
    tags=["activities"],
    # Dependencies set within router — recent-publications is public
)

app.include_router(
    api_leaderboard_router.get_router(),
    prefix="/api/v1/leaderboard",
    tags=["leaderboard"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

app.include_router(
    api_summary_router.get_router(),
    prefix="/api/v1/summary",
    tags=["summary"],
    include_in_schema=False,
)

app.include_router(
    api_coverage_router.get_router(),
    prefix="/api/v1/coverage",
    tags=["coverage"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

app.include_router(
    api_blog_router.get_router(),
    prefix="/api/v1/blog",
    tags=["blog"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

app.include_router(
    api_elections_router.get_router(),
    prefix="/api/v1/elections",
    tags=["elections"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

app.include_router(
    api_review_sessions_router.get_router(),
    prefix="/api/v1/review-sessions",
    tags=["review-sessions"],
    dependencies=[
        Depends(require_route_access(RouteCategory.AUTHENTICATED))
    ],
    include_in_schema=False,
)

app.include_router(
    api_user_router.get_router(),
    prefix="/api/v1/user",
    tags=["user"],
    dependencies=[Depends(require_route_access(RouteCategory.AUTHENTICATED))],
    include_in_schema=False,
)

app.include_router(
    auth_router(is_production),
    prefix="/api/v1/auth",
    tags=["auth"],
    dependencies=[Depends(require_route_access(RouteCategory.PUBLIC))],
)

app.include_router(
    github_webhook_router.get_router(),
    prefix="/webhooks/github",
    tags=["webhooks"],
    include_in_schema=False,
)

app.include_router(
    blog_sync_webhook_router.get_router(),
    prefix="/webhooks/blog-sync",
    tags=["webhooks"],
    include_in_schema=False,
)


@app.get("/api/v1/me", tags=["auth"], include_in_schema=False)
async def get_me(user: Identity = Depends(get_optional_person)):
    """
    Returns the authenticated user's identity info.
    """
    if not user:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "provider": user.provider,
        "provider_user_id": user.provider_user_id,
        "email": user.email,
        "teams": getattr(user, "teams", None),
        "username": user.username,
        "avatar_url": None,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    user = await get_ws_user(websocket)
    if not user:
        await websocket.close(code=1008)
        return

    subscribed: set[str] = set()
    tasks: dict[str, asyncio.Task] = {}

    async def stream_topic(topic: str):
        async for message in pubsub_service.subscribe(topic):
            if message.startswith(":"):  # skip SSE heartbeat artifacts
                continue
            await websocket.send_text(message)

    try:
        while True:
            raw = await websocket.receive_text()
            msg = SubscribeMessage.model_validate_json(raw)
            if msg.action == "subscribe":
                for topic in msg.topics:
                    if topic not in subscribed:
                        subscribed.add(topic)
                        tasks[topic] = asyncio.create_task(stream_topic(topic))
            elif msg.action == "unsubscribe":
                for topic in msg.topics:
                    if topic in tasks:
                        tasks.pop(topic).cancel()
                        subscribed.discard(topic)
    except WebSocketDisconnect:
        for task in tasks.values():
            task.cancel()


# The MCP server: a gated route that hands the request to the SDK's app. Not a mount: a mount at
# /mcp would not match /mcp itself, and the catch-all below would answer with a jurisdiction 404.
app.include_router(mcp_router.get_router(mcp_app))
# Where Supabase's OAuth server sends an MCP client's user to approve it.
app.include_router(oauth_consent_router.get_router(templates))

# Public: see README's Permissions.
app.include_router(activity_feed_router.get_router())
# Constraint: registered ahead of the jurisdiction pages' catch-all.
app.include_router(law_pages_router.get_router(templates))

# Must be last: contains a /{path:path} catch-all for jurisdiction pages
app.include_router(frontend_router(templates))
register_page_redirects(app)
