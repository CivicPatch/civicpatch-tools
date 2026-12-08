"""A jurisdiction's law versions, for the collectors and the team: stored
whole, read back by id."""

import services.law_versions as law_versions_service
from fastapi import APIRouter, Depends, HTTPException
from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, ServiceKey
from schemas.law_versions import LawVersionRequest, LawVersionReuseRequest


def get_router() -> APIRouter:
    router = APIRouter()
    access = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, service_key=ServiceKey.ACCEPTED))

    @router.post("/{jurisdiction_ocdid:path}/law_versions", include_in_schema=False)
    async def post_law_version_endpoint(
        jurisdiction_ocdid: str, body: LawVersionRequest, _: Identity = access
    ):
        try:
            version = await law_versions_service.store_law_version(
                jurisdiction_ocdid, body.source_url, body.kind, body.text
            )
        except law_versions_service.UnknownJurisdiction:
            raise HTTPException(status_code=404, detail=f"No such jurisdiction: {jurisdiction_ocdid}")
        except law_versions_service.NotPlainText:
            raise HTTPException(status_code=422, detail="A law version takes text, not a page: strip the HTML first.")
        return {"data": version.model_dump(mode="json")}

    @router.post("/{jurisdiction_ocdid:path}/law_versions/reuse", include_in_schema=False)
    async def reuse_law_version_endpoint(
        jurisdiction_ocdid: str, body: LawVersionReuseRequest, _: Identity = access
    ):
        """A version this url gave another run within a day, as this jurisdiction's. `data` null means
        nothing to reuse, and the caller fetches."""
        try:
            version = await law_versions_service.reuse_law_version(jurisdiction_ocdid, body.source_url, body.kind)
        except law_versions_service.UnknownJurisdiction:
            raise HTTPException(status_code=404, detail=f"No such jurisdiction: {jurisdiction_ocdid}")
        return {"data": version.model_dump(mode="json") if version else None}

    @router.get("/{jurisdiction_ocdid:path}/law_versions/{law_version_id}", include_in_schema=False)
    async def get_law_version_endpoint(jurisdiction_ocdid: str, law_version_id: str, _: Identity = access):
        try:
            found = await law_versions_service.read_law_version(jurisdiction_ocdid, law_version_id)
        except law_versions_service.LawVersionNotFound:
            raise HTTPException(status_code=404, detail=f"No law version {law_version_id} for {jurisdiction_ocdid}")
        return {"data": {**found.version.model_dump(mode="json"), "text": found.text}}

    return router
