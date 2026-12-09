"""A jurisdiction's laws: one place's law of a kind set or removed at a time. Every change: maintainers only, each
one theirs (README, Permissions)."""

import services.laws as laws_service
from fastapi import APIRouter, Depends, HTTPException
from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole
from schemas.laws import LawSave
from shared.schemas import Law


def _editor(identity: Identity) -> str:
    if identity.user_id is None:
        raise HTTPException(status_code=401, detail="Sign in to edit the jurisdiction.")
    return identity.user_id


REFUSALS = (
    laws_service.UnknownJurisdiction,
    laws_service.UnknownLaw,
    laws_service.DuplicateLaw,
)


def _refusal(error: Exception) -> HTTPException:
    if isinstance(error, laws_service.DuplicateLaw):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, laws_service.UnknownJurisdiction):
        return HTTPException(status_code=404, detail=f"No such jurisdiction: {error}")
    return HTTPException(status_code=404, detail=str(error))


def get_router() -> APIRouter:
    router = APIRouter()
    access = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.REFUSED))

    @router.put("/jurisdictions/{jurisdiction_ocdid:path}/laws", include_in_schema=False)
    async def save_law_endpoint(jurisdiction_ocdid: str, body: Law, identity: Identity = access):
        """Sets the place's law of the body's kind, replacing the one there; answers it as saved."""
        save = LawSave(jurisdiction_ocdid=jurisdiction_ocdid, **body.model_dump())
        try:
            answer = await laws_service.save_laws([save], _editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        [saved] = answer.rows()
        return {"data": saved.model_dump(mode="json")}

    @router.delete("/jurisdictions/{jurisdiction_ocdid:path}/laws/{law_id}", include_in_schema=False)
    async def remove_law_endpoint(jurisdiction_ocdid: str, law_id: str, identity: Identity = access):
        try:
            await laws_service.remove_law(jurisdiction_ocdid, law_id, _editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": None}

    return router
