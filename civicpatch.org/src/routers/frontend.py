import json
import os
import uuid
from typing import cast, Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from core.activity_atom import FEED_TITLE
from database.jurisdictions import get_jurisdiction
from database.people import get_people_by_ids
from services.government_form import jurisdiction_details_fields
from services.laws import get_laws_pane
from database.users import get_user_by_username
from shared.utils.id_utils import OCDID_PREFIX

from schemas.common import Identity, UserRole, has_at_least
from lib.auth import get_optional_person
from lib.blog import get_all_posts, get_post

_is_production = os.getenv("APP_ENVIRONMENT", "").lower() == "production"




# A jurisdiction page's URL is its ocdid, and nothing else.
def _path_to_jurisdiction_ocdid(path: str) -> str:
    if not path.startswith(f"{OCDID_PREFIX}/"):
        raise ValueError(f"not an ocdid path: {path}")
    return path

def _build_user_dict(identity: Optional[Identity]) -> dict:
    if not identity:
        return {"authenticated": False, "email": None, "permissions": build_permissions(None)}
    return {
        "authenticated": True,
        "email": identity.email,
        "user_id": identity.user_id,
        "role": identity.role,
        "permissions": build_permissions(identity),
        "username": identity.username,
        "avatar_url": None,
    }


def needs_username(user: dict) -> bool:
    # A freshly created account's username is its own id (see `database.users.create_user`) —
    # that equality is the signal that sign-up hasn't finished, gating every page until
    # `/login/username` clears it via `POST /api/v1/user/username`.
    return bool(user["authenticated"] and user["user_id"] and user["username"] == user["user_id"])


OVERVIEW_PATH = "/overview"
CONNECT_PATH = "/connect"
PIPELINE_ISSUES_PATH = "/issues/pipeline"
REPORTED_ISSUES_PATH = "/issues/reported"
ACTIVITIES_PATH = "/activities"
ACTIVITY_FEED_PATH = "/activities.xml"
CALENDAR_PATH = "/calendar"


def _with_query(path: str, request: Request) -> str:
    return f"{path}?{request.url.query}" if request.url.query else path


def build_permissions(identity: Optional[Identity]) -> dict:
    role = identity.role if identity else None
    return {
        "can_view_queue_page": has_at_least(role, UserRole.CONTRIBUTORS),
        # One key, because the caller no longer picks a mode: the environment does, server
        # side. Whether you may scrape is a role question; how it dispatches is not.
        "can_scrape": has_at_least(role, UserRole.MAINTAINERS),
        # The state-wide batch trigger, on the Pipelines page — separate from `can_scrape`
        # (a single jurisdiction, from its own page) because it moved to admins-only.
        "can_batch_scrape": has_at_least(role, UserRole.ADMINS),
        "can_view_reviews_page": has_at_least(role, UserRole.DEFAULT),
        "can_view_issues_page": has_at_least(role, UserRole.ADMINS),
        "can_view_activity_page": has_at_least(role, UserRole.DEFAULT),
        # Contract: the same gate as the /api/v1/pipeline_runs/issues routes behind the page.
        "can_view_jurisdiction_issues": has_at_least(role, UserRole.MAINTAINERS),
        "can_edit_jurisdiction_data": has_at_least(role, UserRole.MAINTAINERS),
        # No `can_create_post`: it resolved to `has_at_least(role, DEFAULT)`, which is the
        # ladder's floor, and its route is `AUTHENTICATED` — the same condition. It gated
        # nothing, and the frontend threaded it through eight files to reach one button.
        # Creating a post stays open to any signed-in user; editing one stays maintainer+,
        # under `can_edit_jurisdiction_data`.
        # Create/edit/delete an organization (routers/api/organizations.py) — a structural
        # change to how a jurisdiction's bodies are divided, unlike creating a post within one.
        "can_manage_organizations": has_at_least(role, UserRole.MAINTAINERS),
        "can_reject_scrape": has_at_least(role, UserRole.CONTRIBUTORS),
        "can_cancel_pipeline_run": has_at_least(role, UserRole.ADMINS),
        # Same boundary as cancelling, but a separate key: reading why a run is stuck and
        # stopping it are different acts, and the frontend uses this one to decide whether to
        # poll at all rather than fire a rejected request every few seconds.
        "can_view_temporal_workflow_state": has_at_least(role, UserRole.ADMINS),
        # The debug bucket's copies of each fetched page: the HTML and the markdown extracted.
        "can_view_source_debug": has_at_least(role, UserRole.ADMINS),
        "can_write_config": has_at_least(role, UserRole.MAINTAINERS),
        "can_write_global_config": has_at_least(role, UserRole.ADMINS),
        "can_manage_roles": has_at_least(role, UserRole.ADMINS),
        # A design-review tool, not a data page — gated the same as the rest of the Admin
        # menu rather than opened up, so it stays a dev aid and not a second public surface.
        "can_view_gallery_page": has_at_least(role, UserRole.ADMINS),
        # The same gate as the /api/v1/roster-comparisons routes behind the page.
        "can_view_roster_comparisons": has_at_least(role, UserRole.MAINTAINERS),
        # The same gate as GET /api/v1/reviews/{changeset_id}/pages.
        "can_view_scrape_pages": has_at_least(role, UserRole.MAINTAINERS),
    }


class PageRedirect(Exception):
    def __init__(self, location: str):
        self.location = location


async def _page_redirect_handler(request: Request, exc: Exception) -> RedirectResponse:
    return RedirectResponse(cast(PageRedirect, exc).location, status_code=303)


def register_page_redirects(app: FastAPI) -> None:
    app.add_exception_handler(PageRedirect, _page_redirect_handler)


async def get_page_user(identity: Optional[Identity] = Depends(get_optional_person)) -> dict:
    user = _build_user_dict(identity)
    if needs_username(user):
        raise PageRedirect("/login/username")
    return user


async def require_page_auth(user: dict = Depends(get_page_user)) -> dict:
    if not user["authenticated"]:
        raise PageRedirect("/")
    return user


def require_page_permission(permission_key: str):
    async def _dependency(user: dict = Depends(get_page_user)) -> dict:
        if not user["authenticated"] or not user["permissions"][permission_key]:
            raise PageRedirect("/")
        return user

    return _dependency


def get_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    @router.get("/api/permissions", include_in_schema=False)
    async def permissions(identity: Optional[Identity] = Depends(get_optional_person)):
        user = _build_user_dict(identity)
        return {
            "authenticated": user["authenticated"],
            "data": user,
        }

    @router.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index(request: Request, user: dict = Depends(get_page_user)):
        return templates.TemplateResponse("pages/index.html", {"request": request, "user": user})

    @router.get("/login", response_class=HTMLResponse, include_in_schema=False)
    async def login_page(request: Request, user: dict = Depends(get_page_user)):
        return templates.TemplateResponse(
            "pages/login.html",
            {
                "request": request,
                "user": user,
            },
        )

    @router.get("/login/username", response_class=HTMLResponse, include_in_schema=False)
    async def login_username_page(
        request: Request, identity: Optional[Identity] = Depends(get_optional_person)
    ):
        user = _build_user_dict(identity)
        if not user["authenticated"]:
            return RedirectResponse("/login", status_code=303)
        if not needs_username(user):
            return RedirectResponse("/", status_code=303)
        return templates.TemplateResponse(
            "pages/login-username.html",
            {
                "request": request,
                "user": user,
            },
        )

    @router.get("/bulk-review", response_class=HTMLResponse, include_in_schema=False)
    async def bulk_review_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_queue_page"))
    ):
        return templates.TemplateResponse("pages/bulk-review.html", {"request": request, "user": user})

    @router.get(OVERVIEW_PATH, response_class=HTMLResponse, include_in_schema=False)
    async def overview_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_reviews_page"))
    ):
        return templates.TemplateResponse("pages/review.html", {"request": request, "user": user})

    @router.get("/review", include_in_schema=False)
    async def review_redirect(request: Request):
        return RedirectResponse(_with_query(OVERVIEW_PATH, request), status_code=301)

    @router.get("/review/session", response_class=HTMLResponse, include_in_schema=False)
    async def review_session_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_reviews_page"))
    ):
        return templates.TemplateResponse("pages/review-session.html", {"request": request, "user": user})

    # One page, two views: the page reads which one from its path.
    @router.get(PIPELINE_ISSUES_PATH, response_class=HTMLResponse, include_in_schema=False)
    @router.get(REPORTED_ISSUES_PATH, response_class=HTMLResponse, include_in_schema=False)
    async def issues_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_issues_page"))
    ):
        return templates.TemplateResponse("pages/issues.html", {"request": request, "user": user})

    @router.get("/pipelines", response_class=HTMLResponse, include_in_schema=False)
    async def pipelines_page(
        request: Request, user: dict = Depends(require_page_permission("can_batch_scrape"))
    ):
        return templates.TemplateResponse("pages/pipelines.html", {"request": request, "user": user})

    @router.get("/gallery", response_class=HTMLResponse, include_in_schema=False)
    async def gallery_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_gallery_page"))
    ):
        return templates.TemplateResponse("pages/gallery.html", {"request": request, "user": user})

    @router.get(ACTIVITIES_PATH, response_class=HTMLResponse, include_in_schema=False)
    async def activity_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_activity_page"))
    ):
        return templates.TemplateResponse(
            "pages/activity.html",
            {"request": request, "user": user, "feed_path": ACTIVITY_FEED_PATH, "feed_title": FEED_TITLE},
        )

    @router.get("/roles", response_class=HTMLResponse, include_in_schema=False)
    async def roles_page(
        request: Request, user: dict = Depends(require_page_permission("can_write_config"))
    ):
        return templates.TemplateResponse("pages/roles.html", {"request": request, "user": user})

    @router.get("/imports", response_class=HTMLResponse, include_in_schema=False)
    async def imports_page(
        request: Request, user: dict = Depends(require_page_permission("can_write_config"))
    ):
        return templates.TemplateResponse("pages/imports.html", {"request": request, "user": user})

    @router.get("/roster-comparisons", response_class=HTMLResponse, include_in_schema=False)
    async def roster_comparisons_page(
        request: Request,
        user: dict = Depends(require_page_permission("can_view_roster_comparisons")),
    ):
        return templates.TemplateResponse("pages/roster-comparisons.html", {"request": request, "user": user})

    @router.get("/roster-comparisons/{run_id}", response_class=HTMLResponse, include_in_schema=False)
    async def roster_comparison_page(
        request: Request,
        run_id: uuid.UUID,
        user: dict = Depends(require_page_permission("can_view_roster_comparisons")),
    ):
        context = {"request": request, "user": user, "run_id": str(run_id)}
        return templates.TemplateResponse("pages/roster-comparison.html", context)

    @router.get(CALENDAR_PATH, response_class=HTMLResponse, include_in_schema=False)
    async def changesets_page(
        request: Request, user: dict = Depends(require_page_permission("can_view_activity_page"))
    ):
        # Same gate as the activities page. The scrape control this page carries is gated
        # separately, on `can_scrape`.
        return templates.TemplateResponse("pages/changesets.html", {"request": request, "user": user})

    @router.get("/admin/users", response_class=HTMLResponse, include_in_schema=False)
    async def admin_page(
        request: Request, user: dict = Depends(require_page_permission("can_manage_roles"))
    ):
        return templates.TemplateResponse("pages/admin.html", {"request": request, "user": user})

    @router.get("/~{username}", response_class=HTMLResponse, include_in_schema=False)
    async def user_profile_page(
        request: Request,
        username: str,
        # Same gate as `/admin/users`: this is a moderation view of someone else's account, not a
        # self-service profile.
        user: dict = Depends(require_page_permission("can_manage_roles")),
    ):
        target_user = await get_user_by_username(username)
        if not target_user:
            raise HTTPException(status_code=404, detail="User not found")
        return templates.TemplateResponse(
            "pages/user-profile.html",
            {
                "request": request,
                "user": user,
                "target_user_id": target_user["id"],
                "username": username,
            },
        )

    @router.get(
        "/~{username}/activity",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    async def user_activity_page(
        request: Request,
        username: str,
        user: dict = Depends(require_page_permission("can_manage_roles")),
    ):
        target_user = await get_user_by_username(username)
        if not target_user:
            raise HTTPException(status_code=404, detail="User not found")
        return templates.TemplateResponse(
            "pages/user-activity.html",
            {
                "request": request,
                "user": user,
                "target_user_id": target_user["id"],
                "username": username,
            },
        )

    @router.get(CONNECT_PATH, response_class=HTMLResponse, include_in_schema=False)
    async def connect_page(request: Request, user: dict = Depends(require_page_auth)):
        return templates.TemplateResponse("pages/connect.html", {"request": request, "user": user})

    @router.get("/activity", include_in_schema=False)
    @router.get("/activity/all-activity", include_in_schema=False)
    async def activity_redirect(request: Request):
        return RedirectResponse(_with_query(ACTIVITIES_PATH, request), status_code=301)

    @router.get("/activity/calendar", include_in_schema=False)
    @router.get("/activities/calendar", include_in_schema=False)
    async def calendar_redirect(request: Request):
        return RedirectResponse(_with_query(CALENDAR_PATH, request), status_code=301)

    @router.get("/issues", include_in_schema=False)
    async def issues_redirect(request: Request):
        return RedirectResponse(_with_query(PIPELINE_ISSUES_PATH, request), status_code=301)

    @router.get("/settings", include_in_schema=False)
    async def settings_redirect():
        return RedirectResponse(OVERVIEW_PATH, status_code=301)

    @router.get("/settings/api-keys", include_in_schema=False)
    async def settings_api_keys_redirect():
        return RedirectResponse(CONNECT_PATH, status_code=301)

    @router.get("/blog", response_class=HTMLResponse, include_in_schema=False)
    async def blog_list(request: Request, user: dict = Depends(get_page_user)):
        return templates.TemplateResponse(
            "pages/blog-list.html",
            {"request": request, "user": user, "posts": await get_all_posts()},
        )

    @router.get("/blog/{slug}", response_class=HTMLResponse, include_in_schema=False)
    async def blog_post(request: Request, slug: str, user: dict = Depends(get_page_user)):
        post = await get_post(slug)
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")
        return templates.TemplateResponse(
            "pages/blog-post.html",
            {"request": request, "user": user, "post": post},
        )

    @router.get("/people/{person_id}", response_class=HTMLResponse, include_in_schema=False)
    async def person_page(request: Request, person_id: uuid.UUID, user: dict = Depends(get_page_user)):
        person_key = str(person_id)
        if person_key not in await get_people_by_ids([person_key]):
            raise HTTPException(status_code=404, detail="Person not found")
        return templates.TemplateResponse(
            "pages/person.html", {"request": request, "user": user, "person_id": person_key}
        )

    # Every level of one state. A single path segment, so only a state we hold a record for.
    @router.get("/{state}", response_class=HTMLResponse, include_in_schema=False)
    async def municipalities_page(
        request: Request, state: str, user: dict = Depends(get_page_user)
    ):
        if not await get_jurisdiction(f"{OCDID_PREFIX}/country:us/state:{state}/government"):
            raise HTTPException(status_code=404, detail="State not found")
        return templates.TemplateResponse(
            "pages/municipalities.html",
            {"request": request, "user": user, "state": state},
        )

    @router.get("/{path:path}/issues", response_class=HTMLResponse, include_in_schema=False)
    async def jurisdiction_issues_page(
        request: Request,
        path: str,
        user: dict = Depends(require_page_permission("can_view_jurisdiction_issues")),
    ):
        try:
            jurisdiction_ocdid = _path_to_jurisdiction_ocdid(path)
        except ValueError:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        jurisdiction = await get_jurisdiction(jurisdiction_ocdid)
        if not jurisdiction:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        return templates.TemplateResponse(
            "pages/jurisdiction-issues.html",
            {
                "request": request,
                "jurisdiction_ocdid": jurisdiction_ocdid,
                "jurisdiction_name": jurisdiction.get("data", {}).get("name", ""),
                "user": user,
            },
        )

    @router.get("/{path:path}/activity", response_class=HTMLResponse, include_in_schema=False)
    async def jurisdiction_activity_page(
        request: Request,
        path: str,
        identity: Optional[Identity] = Depends(get_optional_person),
    ):
        # Registered ahead of the /{path:path} catch-all, which would otherwise take
        # ".../government/activity" as a jurisdiction path.
        try:
            jurisdiction_ocdid = _path_to_jurisdiction_ocdid(path)
        except ValueError:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        jurisdiction = await get_jurisdiction(jurisdiction_ocdid)
        if not jurisdiction:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        user = _build_user_dict(identity)
        if needs_username(user):
            return RedirectResponse("/login/username", status_code=303)
        return templates.TemplateResponse(
            "pages/jurisdiction-activity.html",
            {
                "request": request,
                "jurisdiction_ocdid": jurisdiction_ocdid,
                "jurisdiction_name": jurisdiction.get("data", {}).get("name", ""),
                "user": user,
            },
        )

    @router.get("/{path:path}", response_class=HTMLResponse, include_in_schema=False)
    async def jurisdiction_page(
        request: Request,
        path: str,
        identity: Optional[Identity] = Depends(get_optional_person),
    ):
        try:
            jurisdiction_ocdid = _path_to_jurisdiction_ocdid(path)
        except ValueError:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        jurisdiction = await get_jurisdiction(jurisdiction_ocdid)
        if not jurisdiction:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        user = _build_user_dict(identity)
        if needs_username(user):
            return RedirectResponse("/login/username", status_code=303)
        return templates.TemplateResponse(
            "pages/jurisdiction.html",
            {
                "request": request,
                "jurisdiction_ocdid": jurisdiction_ocdid,
                # The same fields the jurisdiction GET adds, so the page needs no second request; the laws pane's
                # only for a signed-in user, who alone sees it.
                "jurisdiction_data": json.dumps(
                    {
                        **jurisdiction,
                        **(await jurisdiction_details_fields(jurisdiction_ocdid)).model_dump(mode="json"),
                        **((await get_laws_pane(jurisdiction_ocdid)).model_dump(mode="json") if identity else {}),
                    }
                ),
                "user": user,
            },
        )

    return router
