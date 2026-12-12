"""A person's file for a law pipeline 1 could not download: stored, then read by the place's next pipeline 1 run in
place of the web, and by every run after until removed or the law's url changes."""

import secrets
from datetime import datetime, timedelta
from typing import cast

import database.blobs as blobs_db
import database.jurisdictions as jurisdictions_db
import database.law_issues as law_issues_db
import database.law_upload_links as law_upload_links_db
import database.law_uploads as law_uploads_db
import database.laws as laws_db
import lib.hash as hash_utils
import services.blobs as blobs_service
import services.collector_runs as collector_runs_service
import services.laws as laws_service
from core.law_uploads import BlockedPlace, blocked_place
from database.database import get_pool
from database.law_upload_links import ValidLink
from environment import get_env_vars
from psycopg import AsyncCursor
from pydantic import BaseModel, ConfigDict
from schemas.laws import LawToUpload
from shared.schemas import LawUpload, LawUploadFile, SavedLaw
from shared.utils.statuses import PipelineRunKind

LAW_UPLOAD_FIELD = "law_upload"
# Long enough to fetch one file and send it; others hand out 5 to 15 minutes (research/chat-law-uploads-research.md).
LINK_LIFETIME = timedelta(minutes=15)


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


class NoLink(Exception):
    """Unknown, used, expired or the wrong token: one answer, so a guess learns nothing."""


class LawUploadLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    law_id: str
    id: str
    token: str
    expires_at: datetime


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
        upload = await _save_law_upload(cur, law, name, blob.id, user_id)
    return await _collect(upload, jurisdiction_ocdid, user_id, dispatch_mode)


async def start_law_uploads(laws: list[LawToUpload], user_id: str) -> list[LawUploadLink]:
    """Every law is checked before any link is made, so a refusal leaves none behind."""
    whole_laws = []
    for law in laws:
        await _jurisdiction_name(law.jurisdiction_ocdid)
        whole_laws.append(await _whole_law(law.jurisdiction_ocdid, law.law_id))
    links = []
    for whole_law in whole_laws:
        token = secrets.token_urlsafe(32)
        issued = await law_upload_links_db.insert_law_upload_link(
            whole_law.id, token_hash(token), user_id, LINK_LIFETIME
        )
        links.append(
            LawUploadLink(
                jurisdiction_ocdid=whole_law.jurisdiction_ocdid,
                law_id=whole_law.id,
                id=issued.id,
                token=token,
                expires_at=issued.expires_at,
            )
        )
    return links


async def get_law_upload_link(link_id: str, token: str) -> ValidLink:
    """Checked before the file is read, so a request without a working link is never held."""
    link = await law_upload_links_db.get_law_upload_link(link_id, token_hash(token))
    if link is None:
        raise NoLink(f"No upload link {link_id}, or it was used, expired or given the wrong token")
    return link


async def upload_law_by_link(
    link: ValidLink, token: str, body: bytes, content_type: str, dispatch_mode: str
) -> UploadedLaw:
    """The link is spent in the save's transaction: a failed save leaves it working."""
    if not body:
        raise EmptyFile()
    name = await _jurisdiction_name(link.jurisdiction_ocdid)
    law = await _whole_law(link.jurisdiction_ocdid, link.law_id)
    blob = await blobs_service.store_blob(body, content_type)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        if not await law_upload_links_db.delete_law_upload_link(cur, link.id, token_hash(token)):
            raise NoLink(f"Upload link {link.id} was used or expired while the file was sent")
        upload = await _save_law_upload(cur, law, name, blob.id, link.created_by_user_id)
    return await _collect(upload, link.jurisdiction_ocdid, link.created_by_user_id, dispatch_mode)


def token_hash(token: str) -> str:
    return hash_utils.hash_string(token, cast(str, get_env_vars()["DATABASE_HASH_KEY"]))


async def get_blocked_places(state: str, limit: int, offset: int) -> tuple[list[BlockedPlace], int]:
    issues, total = await law_issues_db.get_pending_blocked_law_issues(state, limit, offset)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        laws = await laws_db.get_places_laws(cur, [issue.jurisdiction_ocdid for issue in issues])
    places = [
        blocked_place(issue.jurisdiction_ocdid, issue.jurisdiction_name, issue.detail, laws) for issue in issues
    ]
    return places, total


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


async def _save_law_upload(cur: AsyncCursor, law: SavedLaw, name: str, blob_id: str, user_id: str) -> LawUpload:
    upload = await law_uploads_db.insert_law_upload(cur, law.jurisdiction_ocdid, law.id, blob_id, user_id)
    if upload is None:
        raise UnknownLaw(f"No law {law.id} on {law.jurisdiction_ocdid}")
    await laws_service.record_law_change(cur, law.jurisdiction_ocdid, name, LAW_UPLOAD_FIELD, None, upload, user_id)
    return upload


async def _collect(upload: LawUpload, jurisdiction_ocdid: str, user_id: str, dispatch_mode: str) -> UploadedLaw:
    try:
        claimed = await collector_runs_service.start_collection(
            PipelineRunKind.GOVERNING_LAW_COLLECTOR, jurisdiction_ocdid, user_id, dispatch_mode
        )
    except collector_runs_service.AlreadyCollecting:
        return UploadedLaw(upload=upload, pipeline_run_id=None)
    return UploadedLaw(upload=upload, pipeline_run_id=claimed.pipeline_run_id)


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
