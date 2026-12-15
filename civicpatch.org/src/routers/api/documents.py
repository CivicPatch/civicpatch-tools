"""A place's documents: maintainers add and remove them, each change theirs; the collectors' service key reads a
file back for the run."""

import asyncio
from typing import Annotated, Awaitable, Callable

import services.documents as documents_service
from core.document_uploads import EmptyFile, PartOfALaw, UnknownLaw
from core.page_urls import UPLOAD_LINKS_PATH
from fastapi import APIRouter, Depends, Form, Header, HTTPException, Request, Response, UploadFile
from lib.auth import require_route_access
from pydantic import ValidationError
from routers.api.law_versions import FORM_PART_CONTENT_TYPE
from routers.api.laws import editor
from routers.api.pipeline_runs import DISPATCH_MODE
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole
from schemas.documents import DocumentDescription
from shared.utils.file_limits import MAX_FILE_BYTES
from shared.utils.law_zip import ZipRefused

# The type is the uploader's: a browser must save the file, never render it on our origin.
SERVED_AS_DOWNLOAD = {"Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"}

# Held in memory while stored.
MAX_UPLOAD_BYTES = MAX_FILE_BYTES
# Slots x the cap x WEB_CONCURRENCY processes sit in memory at worst: keep it a small share of the app container's
# memory limit (cp-infrastructure apps/civicpatch: base/app.yaml, overlays/prod/qos.yaml).
UPLOAD_SLOTS = 4
# The upload path holds an ocdid, so the cap covers every jurisdiction route; the rest take small JSON.
LIMITED_PATH = "/api/v1/jurisdictions"
LINKS_PATH = UPLOAD_LINKS_PATH
UPLOAD_TOKEN_HEADER = "Upload-Token"
# A raw upload with no type: a pipeline tells a file by its bytes, not this label.
UNKNOWN_CONTENT_TYPE = "application/octet-stream"

REFUSALS = (
    documents_service.UnknownJurisdiction,
    UnknownLaw,
    PartOfALaw,
    EmptyFile,
    documents_service.NoDocument,
    documents_service.NoLink,
    ZipRefused,
)


def _refusal(error: Exception) -> HTTPException:
    if isinstance(error, EmptyFile):
        return HTTPException(status_code=422, detail="The file is empty.")
    if isinstance(error, (PartOfALaw, ZipRefused)):
        return HTTPException(status_code=422, detail=str(error))
    if isinstance(error, documents_service.UnknownJurisdiction):
        return HTTPException(status_code=404, detail=f"No such jurisdiction: {error}")
    if isinstance(error, documents_service.NoLink):
        return HTTPException(status_code=404, detail="No such upload link, or it was used, expired or the token is wrong.")
    return HTTPException(status_code=404, detail=str(error))


async def _refused_as_http[T](call: Awaitable[T]) -> T:
    try:
        return await call
    except REFUSALS as error:
        raise _refusal(error) from error


def _description(sent: str) -> DocumentDescription:
    try:
        return DocumentDescription.model_validate_json(sent)
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=error.errors(include_url=False, include_context=False)) from error


async def _upload_in_a_slot(
    slots: asyncio.Semaphore, upload: Callable[[], Awaitable[documents_service.AddedDocument]]
) -> dict:
    """`upload` reads the body itself, so a file is held in memory only once it has a slot."""
    if slots.locked():
        raise HTTPException(status_code=429, detail="Too many uploads at once. Try again in a minute.")
    async with slots:
        try:
            added = await upload()
        except REFUSALS as error:
            raise _refusal(error) from error
    return {"data": added.model_dump(mode="json")}


def get_router() -> APIRouter:
    router = APIRouter()
    maintainer = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.REFUSED))
    collector = Depends(require_route_access(RouteCategory.SERVICE))
    upload_slots = asyncio.Semaphore(UPLOAD_SLOTS)

    @router.post("/jurisdictions/{jurisdiction_ocdid:path}/documents", include_in_schema=False)
    async def add_document_endpoint(
        jurisdiction_ocdid: str,
        file: UploadFile,
        description: Annotated[str, Form()],
        identity: Identity = maintainer,
    ):
        """The file and `description` (JSON, `DocumentDescription`). A law's text, or a copy of a law's url, starts a
        pipeline 1 run unless one is going, when `pipeline_run_id` is null and the next run reads it."""
        described = _description(description)

        async def upload() -> documents_service.AddedDocument:
            return await documents_service.add_document(
                jurisdiction_ocdid,
                described,
                await file.read(),
                file.content_type or FORM_PART_CONTENT_TYPE,
                editor(identity),
                DISPATCH_MODE,
            )

        return await _upload_in_a_slot(upload_slots, upload)

    @router.put("/upload-links/{link_id}", include_in_schema=False)
    async def add_document_by_link_endpoint(
        link_id: str, request: Request, upload_token: Annotated[str, Header(alias=UPLOAD_TOKEN_HEADER)]
    ):
        """The raw file, sent by a maintainer's chat with the token its link came with; works once."""
        try:
            link = await documents_service.get_upload_link(link_id, upload_token)
        except REFUSALS as error:
            raise _refusal(error) from error

        async def upload() -> documents_service.AddedDocument:
            return await documents_service.add_document_by_link(
                link,
                upload_token,
                await request.body(),
                request.headers.get("content-type") or UNKNOWN_CONTENT_TYPE,
                DISPATCH_MODE,
            )

        return await _upload_in_a_slot(upload_slots, upload)

    @router.get("/jurisdictions/{jurisdiction_ocdid:path}/documents", include_in_schema=False)
    async def get_documents_endpoint(jurisdiction_ocdid: str, _: Identity = maintainer):
        """Newest first."""
        documents = await _refused_as_http(documents_service.get_documents(jurisdiction_ocdid))
        return {"data": [document.model_dump(mode="json") for document in documents]}

    @router.delete("/jurisdictions/{jurisdiction_ocdid:path}/documents/{document_id}", include_in_schema=False)
    async def remove_document_endpoint(jurisdiction_ocdid: str, document_id: str, identity: Identity = maintainer):
        await _refused_as_http(documents_service.remove_document(jurisdiction_ocdid, document_id, editor(identity)))
        return {"data": None}

    @router.get("/documents/{document_id}/file", include_in_schema=False)
    async def get_document_file_endpoint(document_id: str, _: Identity = collector):
        """The file as added, for the run that reads it in place of a url."""
        try:
            found = await documents_service.read_document_file(document_id)
        except documents_service.NoDocument:
            raise HTTPException(status_code=404, detail=f"No document file {document_id}")
        return Response(content=found.body, media_type=found.content_type, headers=SERVED_AS_DOWNLOAD)

    return router
