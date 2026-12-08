"""Laws, one row of a jurisdiction at a time or a whole list at once. Every change: maintainers only, each one
theirs (README, Permissions)."""

import services.laws as laws_service
from fastapi import APIRouter, Depends, HTTPException, Query
from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole
from schemas.law_lists import LawList, ListRefusedDetail
from schemas.laws import LawChange


def _editor(identity: Identity) -> str:
    if identity.user_id is None:
        raise HTTPException(status_code=401, detail="Sign in to edit the jurisdiction.")
    return identity.user_id


REFUSALS = (
    laws_service.UnknownJurisdiction,
    laws_service.UnknownLaw,
    laws_service.DuplicateLaw,
    laws_service.ListRefused,
)


def _refusal(error: Exception) -> HTTPException:
    if isinstance(error, laws_service.ListRefused):
        detail = ListRefusedDetail(message=str(error), problems=error.problems)
        return HTTPException(status_code=422, detail=detail.model_dump(mode="json"))
    if isinstance(error, laws_service.DuplicateLaw):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, laws_service.UnknownJurisdiction):
        return HTTPException(status_code=404, detail=f"No such jurisdiction: {error}")
    return HTTPException(status_code=404, detail=str(error))


def get_router() -> APIRouter:
    router = APIRouter()
    access = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.REFUSED))

    @router.post("/jurisdictions/{jurisdiction_ocdid:path}/laws", status_code=201, include_in_schema=False)
    async def add_law_endpoint(jurisdiction_ocdid: str, body: LawChange, identity: Identity = access):
        try:
            saved = await laws_service.add_law(jurisdiction_ocdid, body, _editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": saved.model_dump(mode="json")}

    @router.put("/jurisdictions/{jurisdiction_ocdid:path}/laws/{law_id}", include_in_schema=False)
    async def update_law_endpoint(jurisdiction_ocdid: str, law_id: str, body: LawChange, identity: Identity = access):
        try:
            saved = await laws_service.update_law(jurisdiction_ocdid, law_id, body, _editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": saved.model_dump(mode="json")}

    @router.delete("/jurisdictions/{jurisdiction_ocdid:path}/laws/{law_id}", include_in_schema=False)
    async def remove_law_endpoint(jurisdiction_ocdid: str, law_id: str, identity: Identity = access):
        try:
            await laws_service.remove_law(jurisdiction_ocdid, law_id, _editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": None}

    @router.get("/law_lists", include_in_schema=False, dependencies=[access])
    async def get_law_lists_endpoint(state: str = Query(pattern=r"^[a-z]{2}$")):
        lists = await laws_service.get_law_lists(state)
        return {"data": [summary.model_dump(mode="json") for summary in lists]}

    @router.post("/law_lists", include_in_schema=False)
    async def save_law_list_endpoint(body: LawList, identity: Identity = access):
        try:
            answer = await laws_service.save_law_list(body, _editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": answer.model_dump(mode="json")}

    return router
