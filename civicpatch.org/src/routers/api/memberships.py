from datetime import date

from database import membership_history, memberships
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory
from schemas.pagination import pagination_offset, pagination_total_pages
from services.unmatched_terms import unmatched_terms_page


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get("/unmatched", include_in_schema=False)
    async def unmatched_text_endpoint(
        page: int = Query(1, ge=1),
        per_page: int = Query(20, ge=1, le=100),
        user: Identity = Depends(require_route_access(RouteCategory.TEAM_REQUIRED)),
    ):
        total, terms = await unmatched_terms_page(per_page, pagination_offset(page, per_page))
        return {
            "data": {"meta_unmatched_text": [term.model_dump() for term in terms]},
            "total_items": total,
            "page": page,
            "total_pages": pagination_total_pages(total, per_page),
        }

    @router.get("/history/{jurisdiction_ocdid:path}")
    async def list_membership_history_endpoint(jurisdiction_ocdid: str):
        """Every period anyone was listed in this jurisdiction, open and closed, as UTC days.

        Days, not the timestamps `/{jurisdiction_ocdid}` gives: a roster date names a day.
        """
        return {"data": {"memberships": await membership_history.get_for_jurisdiction(jurisdiction_ocdid)}}

    # Declared after `/unmatched` and `/history`: `:path` matches greedily, so the reverse order
    # would read "unmatched" or "history" as the start of a jurisdiction ocdid.
    @router.get("/{jurisdiction_ocdid:path}")
    async def list_memberships_endpoint(
        jurisdiction_ocdid: str,
        as_of: date | None = None,
    ):
        return {
            "data": {
                "memberships": await memberships.list_by_person(
                    jurisdiction_ocdid, as_of
                )
            }
        }

    return router
