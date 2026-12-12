"""A place's documents: a file a person added, a copy of a url a pipeline couldn't download, or a file a clerk sent.
A law's text, or a copy of a law's url, is read by the place's next pipeline 1 run in place of the web."""

import secrets
from datetime import datetime, timedelta
from typing import cast

import database.blobs as blobs_db
import database.blocked_downloads as blocked_downloads_db
import database.documents as documents_db
import database.jurisdictions as jurisdictions_db
import database.laws as laws_db
import database.upload_links as upload_links_db
import lib.hash as hash_utils
import services.blobs as blobs_service
import services.collector_runs as collector_runs_service
import services.governing_law as governing_law_service
import services.laws as laws_service
from core.documents import BlockedDownload, blocked_download, starts_a_law_run
from database.database import get_pool
from database.upload_links import ValidLink
from environment import get_env_vars
from psycopg import AsyncCursor
from pydantic import BaseModel, ConfigDict
from schemas.documents import Document, DocumentDescription, DocumentToUpload, LoggedDocument
from shared.schemas import DocumentFile, SavedLaw
from shared.utils.statuses import PipelineRunKind

DOCUMENT_FIELD = "document"
# Long enough to fetch one file and send it; others hand out 5 to 15 minutes (research/chat-law-uploads-research.md).
LINK_LIFETIME = timedelta(minutes=15)


class UnknownJurisdiction(Exception):
    pass


class UnknownLaw(Exception):
    pass


class PartOfALaw(Exception):
    """A law's text is the whole law, and a run reads no copy of a part's url: send the whole law's text instead."""


class EmptyFile(Exception):
    pass


class NoDocument(Exception):
    pass


class NoLink(Exception):
    """Unknown, used, expired or the wrong token: one answer, so a guess learns nothing."""


class UploadLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    title: str
    id: str
    token: str
    expires_at: datetime


class AddedDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    document: Document
    # None when it starts no run, or a run of the place was already going: the next run reads it.
    pipeline_run_id: str | None


async def add_document(
    jurisdiction_ocdid: str,
    description: DocumentDescription,
    body: bytes,
    content_type: str,
    user_id: str,
    dispatch_mode: str,
) -> AddedDocument:
    if not body:
        raise EmptyFile()
    name = await _jurisdiction_name(jurisdiction_ocdid)
    await _check_law(jurisdiction_ocdid, description)
    blob = await blobs_service.store_blob(body, content_type)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        document = await _save(cur, jurisdiction_ocdid, name, description, blob.id, user_id)
    return await _collect(document, user_id, dispatch_mode)


async def start_uploads(documents: list[DocumentToUpload], user_id: str) -> list[UploadLink]:
    """Every document is checked before any link is made, so a refusal leaves none behind."""
    for document in documents:
        await _jurisdiction_name(document.jurisdiction_ocdid)
        await _check_law(document.jurisdiction_ocdid, document.description)
    links = []
    for document in documents:
        token = secrets.token_urlsafe(32)
        issued = await upload_links_db.insert_upload_link(
            document.jurisdiction_ocdid, document.description, token_hash(token), user_id, LINK_LIFETIME
        )
        links.append(
            UploadLink(
                jurisdiction_ocdid=document.jurisdiction_ocdid,
                title=document.description.title,
                id=issued.id,
                token=token,
                expires_at=issued.expires_at,
            )
        )
    return links


async def get_upload_link(link_id: str, token: str) -> ValidLink:
    """Checked before the file is read, so a request without a working link is never held."""
    link = await upload_links_db.get_upload_link(link_id, token_hash(token))
    if link is None:
        raise NoLink(f"No upload link {link_id}, or it was used, expired or given the wrong token")
    return link


async def add_document_by_link(
    link: ValidLink, token: str, body: bytes, content_type: str, dispatch_mode: str
) -> AddedDocument:
    """The link is spent in the save's transaction: a failed save leaves it working."""
    if not body:
        raise EmptyFile()
    name = await _jurisdiction_name(link.jurisdiction_ocdid)
    await _check_law(link.jurisdiction_ocdid, link.description)
    blob = await blobs_service.store_blob(body, content_type)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        if not await upload_links_db.delete_upload_link(cur, link.id, token_hash(token)):
            raise NoLink(f"Upload link {link.id} was used or expired while the file was sent")
        document = await _save(cur, link.jurisdiction_ocdid, name, link.description, blob.id, link.created_by_user_id)
    return await _collect(document, link.created_by_user_id, dispatch_mode)


def token_hash(token: str) -> str:
    return hash_utils.hash_string(token, cast(str, get_env_vars()["DATABASE_HASH_KEY"]))


async def get_blocked_downloads(state: str, limit: int, offset: int) -> tuple[list[BlockedDownload], int]:
    issues, total = await blocked_downloads_db.get_pending_blocked_issues(state, limit, offset)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        laws = await laws_db.get_places_laws(cur, [issue.jurisdiction_ocdid for issue in issues])
    downloads = [
        blocked_download(issue.jurisdiction_ocdid, issue.jurisdiction_name, issue.kind, issue.detail, issue.failing, laws)
        for issue in issues
    ]
    return downloads, total


async def get_documents(jurisdiction_ocdid: str) -> list[Document]:
    await _jurisdiction_name(jurisdiction_ocdid)
    return await documents_db.get_documents(jurisdiction_ocdid)


async def remove_document(jurisdiction_ocdid: str, document_id: str, user_id: str) -> None:
    """A law it was the text of reads the web again on the next run."""
    name = await _jurisdiction_name(jurisdiction_ocdid)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        removed = await documents_db.delete_document(cur, jurisdiction_ocdid, document_id)
        if removed is None:
            raise NoDocument(f"No document {document_id} on {jurisdiction_ocdid}")
        await laws_service.record_law_change(cur, jurisdiction_ocdid, name, DOCUMENT_FIELD, _logged(removed), None, user_id)


async def read_document_file(document_id: str) -> DocumentFile:
    """Raises NoDocument when the document, or its file's object, is gone."""
    document = await documents_db.get_document(document_id)
    if document is None:
        raise NoDocument(f"No document {document_id}")
    blob = await blobs_db.get_blob(document.file_blob_id)
    if blob is None:
        raise NoDocument(f"No file for document {document_id}")
    try:
        body = await blobs_service.read_blob(blob.id)
    except blobs_service.BlobNotFound:
        raise NoDocument(f"No file for document {document_id}")
    return DocumentFile(body=body, content_type=blob.content_type)


async def _save(
    cur: AsyncCursor, jurisdiction_ocdid: str, name: str, description: DocumentDescription, blob_id: str, user_id: str
) -> Document:
    document = await documents_db.insert_document(cur, jurisdiction_ocdid, description, blob_id, user_id)
    if document is None:
        raise UnknownLaw(f"Law {description.law_id} was removed while the file was sent")
    await laws_service.record_law_change(cur, jurisdiction_ocdid, name, DOCUMENT_FIELD, None, _logged(document), user_id)
    return document


def _logged(document: Document) -> LoggedDocument:
    return LoggedDocument(id=document.id, kind=document.kind, law_id=document.law_id)


async def _collect(document: Document, user_id: str, dispatch_mode: str) -> AddedDocument:
    laws_read = await governing_law_service.laws_read_by(document.jurisdiction_ocdid)
    if not starts_a_law_run(document, laws_read):
        return AddedDocument(document=document, pipeline_run_id=None)
    try:
        claimed = await collector_runs_service.start_collection(
            PipelineRunKind.GOVERNING_LAW_COLLECTOR, document.jurisdiction_ocdid, user_id, dispatch_mode
        )
    except collector_runs_service.AlreadyCollecting:
        return AddedDocument(document=document, pipeline_run_id=None)
    return AddedDocument(document=document, pipeline_run_id=claimed.pipeline_run_id)


async def _jurisdiction_name(jurisdiction_ocdid: str) -> str:
    name = await jurisdictions_db.get_active_jurisdiction_name(jurisdiction_ocdid)
    if name is None:
        raise UnknownJurisdiction(jurisdiction_ocdid)
    return name


async def _check_law(jurisdiction_ocdid: str, description: DocumentDescription) -> None:
    """A law a document is the text of is a whole law of the document's place; a copy is never of a part's url."""
    if description.copy_of_url is not None:
        await _refuse_a_parts_url(description.copy_of_url)
    if description.law_id is None:
        return
    law = await _law(jurisdiction_ocdid, description.law_id)
    if law.part_of_law_id is not None:
        raise PartOfALaw(f"Law {law.id} is a part of law {law.part_of_law_id}: add the whole law's text there")


async def _refuse_a_parts_url(url: str) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.get_part_by_url(cur, url)
    if part is not None:
        raise PartOfALaw(
            f"{url} is a part of law {part.part_of_law_id}: send that law's whole text with its law_id instead"
        )


async def _law(jurisdiction_ocdid: str, law_id: str) -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.get_law(cur, jurisdiction_ocdid, law_id)
    if law is None:
        raise UnknownLaw(f"No law {law_id} on {jurisdiction_ocdid}")
    return law
