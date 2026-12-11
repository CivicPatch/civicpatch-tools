"""A law's uploaded file, for where pipeline 1 can't download it: maintainers upload and remove it, each change
theirs; the collectors' service key reads it back for the run."""

import services.law_uploads as law_uploads_service
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from lib.auth import require_route_access
from routers.api.law_versions import FORM_PART_CONTENT_TYPE
from routers.api.laws import editor
from routers.api.pipeline_runs import DISPATCH_MODE
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole

# The type is the uploader's: a browser must save the file, never render it on our origin.
SERVED_AS_DOWNLOAD = {"Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"}

# A scan of a whole charter fits well under it; held in memory while stored (plan: 2026-12-10-law-uploads.md).
MAX_UPLOAD_BYTES = 100 * 1024 * 1024

REFUSALS = (
    law_uploads_service.UnknownJurisdiction,
    law_uploads_service.UnknownLaw,
    law_uploads_service.PartOfALaw,
    law_uploads_service.EmptyFile,
    law_uploads_service.NoUpload,
)


def _refusal(error: Exception) -> HTTPException:
    if isinstance(error, law_uploads_service.EmptyFile):
        return HTTPException(status_code=422, detail="The file is empty.")
    if isinstance(error, law_uploads_service.PartOfALaw):
        return HTTPException(status_code=422, detail=str(error))
    if isinstance(error, law_uploads_service.UnknownJurisdiction):
        return HTTPException(status_code=404, detail=f"No such jurisdiction: {error}")
    return HTTPException(status_code=404, detail=str(error))


def _refuse_too_large(file: UploadFile) -> None:
    # Starlette counts a multipart file's size as it spools it, before the route runs.
    assert file.size is not None
    if file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"The file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB.")


def get_router() -> APIRouter:
    router = APIRouter()
    maintainer = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.REFUSED))
    collector = Depends(require_route_access(RouteCategory.SERVICE))

    @router.post("/jurisdictions/{jurisdiction_ocdid:path}/laws/{law_id}/upload", include_in_schema=False)
    async def upload_law_endpoint(jurisdiction_ocdid: str, law_id: str, file: UploadFile, identity: Identity = maintainer):
        """The law's file, read by pipeline 1 in place of its url; starts a run unless one is going, when
        `pipeline_run_id` is null and the next run reads it."""
        _refuse_too_large(file)
        try:
            uploaded = await law_uploads_service.upload_law(
                jurisdiction_ocdid,
                law_id,
                await file.read(),
                file.content_type or FORM_PART_CONTENT_TYPE,
                editor(identity),
                DISPATCH_MODE,
            )
        except REFUSALS as error:
            raise _refusal(error) from error
        return {"data": uploaded.model_dump(mode="json")}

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
