"""A law's uploaded file, for where pipeline 1 can't download it: maintainers upload and remove it, each change
theirs; the collectors' service key reads it back for the run."""

import asyncio
from typing import Annotated, Awaitable, Callable

import services.law_uploads as law_uploads_service
from core.page_urls import LAW_UPLOAD_LINKS_PATH
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, UploadFile
from lib.auth import require_route_access
from routers.api.law_versions import FORM_PART_CONTENT_TYPE
from routers.api.laws import editor
from routers.api.pipeline_runs import DISPATCH_MODE
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole
from shared.utils.file_limits import MAX_FILE_BYTES

# The type is the uploader's: a browser must save the file, never render it on our origin.
SERVED_AS_DOWNLOAD = {"Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"}

# Held in memory while stored.
MAX_UPLOAD_BYTES = MAX_FILE_BYTES
# Slots x the cap x WEB_CONCURRENCY processes sit in memory at worst: keep it a small share of the app container's
# memory limit (cp-infrastructure apps/civicpatch: base/app.yaml, overlays/prod/qos.yaml).
UPLOAD_SLOTS = 4
# The upload path holds an ocdid, so the cap covers every jurisdiction route; the rest take small JSON.
LIMITED_PATH = "/api/v1/jurisdictions"
LINKS_PATH = LAW_UPLOAD_LINKS_PATH
UPLOAD_TOKEN_HEADER = "Upload-Token"
# A raw upload with no type: pipeline 1 tells a file by its bytes, not this label.
UNKNOWN_CONTENT_TYPE = "application/octet-stream"

REFUSALS = (
    law_uploads_service.UnknownJurisdiction,
    law_uploads_service.UnknownLaw,
    law_uploads_service.PartOfALaw,
    law_uploads_service.EmptyFile,
    law_uploads_service.NoUpload,
    law_uploads_service.NoLink,
)


def _refusal(error: Exception) -> HTTPException:
    if isinstance(error, law_uploads_service.EmptyFile):
        return HTTPException(status_code=422, detail="The file is empty.")
    if isinstance(error, law_uploads_service.PartOfALaw):
        return HTTPException(status_code=422, detail=str(error))
    if isinstance(error, law_uploads_service.UnknownJurisdiction):
        return HTTPException(status_code=404, detail=f"No such jurisdiction: {error}")
    if isinstance(error, law_uploads_service.NoLink):
        return HTTPException(status_code=404, detail="No such upload link, or it was used, expired or the token is wrong.")
    return HTTPException(status_code=404, detail=str(error))


async def _upload_in_a_slot(
    slots: asyncio.Semaphore, upload: Callable[[], Awaitable[law_uploads_service.UploadedLaw]]
) -> dict:
    """`upload` reads the body itself, so a file is held in memory only once it has a slot."""
    if slots.locked():
        raise HTTPException(status_code=429, detail="Too many uploads at once. Try again in a minute.")
    async with slots:
        try:
            uploaded = await upload()
        except REFUSALS as error:
            raise _refusal(error) from error
    return {"data": uploaded.model_dump(mode="json")}


def get_router() -> APIRouter:
    router = APIRouter()
    maintainer = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.REFUSED))
    collector = Depends(require_route_access(RouteCategory.SERVICE))
    upload_slots = asyncio.Semaphore(UPLOAD_SLOTS)

    @router.post("/jurisdictions/{jurisdiction_ocdid:path}/laws/{law_id}/upload", include_in_schema=False)
    async def upload_law_endpoint(jurisdiction_ocdid: str, law_id: str, file: UploadFile, identity: Identity = maintainer):
        """The law's file, read by pipeline 1 in place of its url; starts a run unless one is going, when
        `pipeline_run_id` is null and the next run reads it."""
        async def upload() -> law_uploads_service.UploadedLaw:
            return await law_uploads_service.upload_law(
                jurisdiction_ocdid,
                law_id,
                await file.read(),
                file.content_type or FORM_PART_CONTENT_TYPE,
                editor(identity),
                DISPATCH_MODE,
            )

        return await _upload_in_a_slot(upload_slots, upload)

    @router.put("/law-upload-links/{link_id}", include_in_schema=False)
    async def upload_law_by_link_endpoint(
        link_id: str, request: Request, upload_token: Annotated[str, Header(alias=UPLOAD_TOKEN_HEADER)]
    ):
        """The raw file, sent by a maintainer's chat with the token its link came with; works once."""
        try:
            link = await law_uploads_service.get_law_upload_link(link_id, upload_token)
        except REFUSALS as error:
            raise _refusal(error) from error

        async def upload() -> law_uploads_service.UploadedLaw:
            return await law_uploads_service.upload_law_by_link(
                link,
                upload_token,
                await request.body(),
                request.headers.get("content-type") or UNKNOWN_CONTENT_TYPE,
                DISPATCH_MODE,
            )

        return await _upload_in_a_slot(upload_slots, upload)

    @router.delete("/jurisdictions/{jurisdiction_ocdid:path}/laws/{law_id}/upload", include_in_schema=False)
    async def remove_law_upload_endpoint(jurisdiction_ocdid: str, law_id: str, identity: Identity = maintainer):
        try:
            await law_uploads_service.remove_law_upload(jurisdiction_ocdid, law_id, editor(identity))
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": None}

    @router.get("/law-uploads/{law_upload_id}/file", include_in_schema=False)
    async def get_law_upload_file_endpoint(law_upload_id: str, _: Identity = collector):
        """The file as uploaded, for the run that reads it in place of the law's url."""
        try:
            found = await law_uploads_service.read_law_upload_file(law_upload_id)
        except law_uploads_service.NoUpload:
            raise HTTPException(status_code=404, detail=f"No law upload file {law_upload_id}")
        return Response(content=found.body, media_type=found.content_type, headers=SERVED_AS_DOWNLOAD)

    return router
