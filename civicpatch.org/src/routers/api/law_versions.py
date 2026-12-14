"""A law's versions and parts, for the collectors and the team: stored whole, read back by id."""

import services.law_versions as law_versions_service
import services.laws as laws_service
from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole
from schemas.law_versions import LawPartsRequest

# RFC 7578 4.4: a form part that names no content type is text/plain.
FORM_PART_CONTENT_TYPE = "text/plain"


def get_router() -> APIRouter:
    router = APIRouter()
    access = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, service_key=ServiceKey.ACCEPTED))
    maintainer_access = Depends(
        require_route_access(RouteCategory.TEAM_REQUIRED, required_role=UserRole.MAINTAINERS, service_key=ServiceKey.ACCEPTED)
    )

    @router.post("/laws/{law_id}/versions", include_in_schema=False)
    async def post_law_version_endpoint(
        law_id: str,
        file: UploadFile,
        source_url: str = Form(),
        text: str = Form(),
        pipeline_run_id: str = Form(),
        _: Identity = access,
    ):
        """The text and the file it was read from. The same text again moves the version's `last_checked_at`;
        a changed text adds a version."""
        file_content_type = file.content_type or FORM_PART_CONTENT_TYPE
        try:
            version = await law_versions_service.store_law_version(
                law_id, source_url, text, await file.read(), file_content_type, pipeline_run_id
            )
        except law_versions_service.UnknownLaw:
            raise HTTPException(status_code=404, detail=f"No such law: {law_id}")
        except law_versions_service.NotPlainText:
            raise HTTPException(status_code=422, detail="A law version takes text, not a page: strip the HTML first.")
        return {"data": version.model_dump(mode="json")}

    @router.get("/laws/{law_id}/versions/checked", include_in_schema=False)
    async def get_checked_law_version_endpoint(law_id: str, _: Identity = access):
        """The version a run checked within a day. `data` null means none, and the caller fetches."""
        try:
            version = await law_versions_service.get_checked_law_version(law_id)
        except law_versions_service.UnknownLaw:
            raise HTTPException(status_code=404, detail=f"No such law: {law_id}")
        return {"data": version.model_dump(mode="json") if version else None}

    @router.get("/law_versions/{law_version_id}", include_in_schema=False)
    async def get_law_version_endpoint(law_version_id: str, _: Identity = maintainer_access):
        try:
            found = await law_versions_service.read_law_version(law_version_id)
        except law_versions_service.LawVersionNotFound:
            raise HTTPException(status_code=404, detail=f"No law version {law_version_id}")
        return {"data": {**found.version.model_dump(mode="json"), "text": found.text}}

    @router.put("/laws/{law_id}/parts", include_in_schema=False)
    async def put_law_parts_endpoint(law_id: str, body: LawPartsRequest, _: Identity = access):
        """The law's parts, in its table of contents' order; a url saved before answers the same row."""
        try:
            parts = await laws_service.save_parts(law_id, body.parts, body.pipeline_run_id)
        except laws_service.UnknownLaw:
            raise HTTPException(status_code=404, detail=f"No such law: {law_id}")
        return {"data": [part.model_dump(mode="json") for part in parts]}

    return router
