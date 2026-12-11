"""A person's file for a law pipeline 1 could not download: stored, then read by the place's next pipeline 1 run in
place of the web, and by every run after until removed or the law's url changes."""

import database.blobs as blobs_db
import database.jurisdictions as jurisdictions_db
import database.law_uploads as law_uploads_db
import database.laws as laws_db
import services.blobs as blobs_service
import services.collector_runs as collector_runs_service
import services.laws as laws_service
from database.database import get_pool
from pydantic import BaseModel
from shared.schemas import LawUpload, LawUploadFile, SavedLaw
from shared.utils.statuses import PipelineRunKind

LAW_UPLOAD_FIELD = "law_upload"


class UnknownJurisdiction(Exception):
    pass


class UnknownLaw(Exception):
    pass


class PartOfALaw(Exception):
    """An upload stands for a whole law; a part that failed alone is read again by the next run."""


class EmptyFile(Exception):
    pass


class NoUpload(Exception):
    pass


class UploadedLaw(BaseModel):
    upload: LawUpload
    # None when a run of the place was already going: the next run reads the file.
    pipeline_run_id: str | None


async def upload_law(
    jurisdiction_ocdid: str, law_id: str, body: bytes, content_type: str, user_id: str, dispatch_mode: str
) -> UploadedLaw:
    if not body:
        raise EmptyFile()
    name = await _jurisdiction_name(jurisdiction_ocdid)
    law = await _whole_law(jurisdiction_ocdid, law_id)
    blob = await blobs_service.store_blob(body, content_type)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        upload = await law_uploads_db.insert_law_upload(cur, law.jurisdiction_ocdid, law.id, blob.id, user_id)
        if upload is None:
            raise UnknownLaw(f"No law {law_id} on {jurisdiction_ocdid}")
        await laws_service.record_law_change(cur, jurisdiction_ocdid, name, LAW_UPLOAD_FIELD, None, upload, user_id)
    try:
        claimed = await collector_runs_service.start_collection(
            PipelineRunKind.GOVERNING_LAW_COLLECTOR, jurisdiction_ocdid, user_id, dispatch_mode
        )
    except collector_runs_service.AlreadyCollecting:
        return UploadedLaw(upload=upload, pipeline_run_id=None)
    return UploadedLaw(upload=upload, pipeline_run_id=claimed.pipeline_run_id)


async def remove_law_upload(jurisdiction_ocdid: str, law_id: str, user_id: str) -> None:
    """Every upload of the law goes, so the next run reads the web again."""
    name = await _jurisdiction_name(jurisdiction_ocdid)
    await _whole_law(jurisdiction_ocdid, law_id)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        removed = await law_uploads_db.delete_law_uploads(cur, law_id)
        if not removed:
            raise NoUpload(f"No file uploaded for law {law_id}")
        for upload in removed:
            await laws_service.record_law_change(cur, jurisdiction_ocdid, name, LAW_UPLOAD_FIELD, upload, None, user_id)


async def read_law_upload_file(upload_id: str) -> LawUploadFile:
    """Raises NoUpload when the upload, or its file's object, is gone."""
    upload = await law_uploads_db.get_law_upload(upload_id)
    if upload is None:
        raise NoUpload(f"No law upload {upload_id}")
    blob = await blobs_db.get_blob(upload.file_blob_id)
    if blob is None:
        raise NoUpload(f"No file for law upload {upload_id}")
    try:
        body = await blobs_service.read_blob(blob.id)
    except blobs_service.BlobNotFound:
        raise NoUpload(f"No file for law upload {upload_id}")
    return LawUploadFile(body=body, content_type=blob.content_type)


async def _jurisdiction_name(jurisdiction_ocdid: str) -> str:
    name = await jurisdictions_db.get_active_jurisdiction_name(jurisdiction_ocdid)
    if name is None:
        raise UnknownJurisdiction(jurisdiction_ocdid)
    return name


async def _whole_law(jurisdiction_ocdid: str, law_id: str) -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.get_law(cur, jurisdiction_ocdid, law_id)
    if law is None:
        raise UnknownLaw(f"No law {law_id} on {jurisdiction_ocdid}")
    if law.part_of_law_id is not None:
        raise PartOfALaw(f"Law {law_id} is a part of law {law.part_of_law_id}: upload the whole law there")
    return law
