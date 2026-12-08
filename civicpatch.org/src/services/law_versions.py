"""A law version: its text a blob, its row in `law_versions`, both reached
only through here so the pipeline never holds bucket credentials."""

from datetime import timedelta

import database.governing_law as governing_law_db
import database.law_versions as law_versions_db
import services.blobs as blobs_service
from core import law_versions
from pydantic import BaseModel
from shared.schemas import LawKind, LawVersion


class LawVersionText(BaseModel):
    version: LawVersion
    text: str


# A batch reads the same statutes for every town: fetched once a day is enough.
REUSE_WITHIN = timedelta(days=1)


class UnknownJurisdiction(Exception):
    pass


class NotPlainText(Exception):
    pass


class LawVersionNotFound(Exception):
    pass


async def store_law_version(jurisdiction_ocdid: str, source_url: str, kind: LawKind, text: str) -> LawVersion:
    """Refuses text that still carries HTML: a version holds text, never the page it came from."""
    if await governing_law_db.get_governing_law_row(jurisdiction_ocdid) is None:
        raise UnknownJurisdiction(jurisdiction_ocdid)
    if law_versions.carries_html(text):
        raise NotPlainText()
    blob = await blobs_service.store_blob(text.encode(), law_versions.CONTENT_TYPE)
    return await law_versions_db.insert_law_version(jurisdiction_ocdid, source_url, kind, blob.id, None)


async def reuse_law_version(jurisdiction_ocdid: str, source_url: str, kind: LawKind) -> LawVersion | None:
    """This jurisdiction's row for a text another run stored from this url within the window, so
    the run asks the state's site nothing. None when there is none to reuse."""
    if await governing_law_db.get_governing_law_row(jurisdiction_ocdid) is None:
        raise UnknownJurisdiction(jurisdiction_ocdid)
    recent = await law_versions_db.get_recent_law_version(source_url, REUSE_WITHIN)
    if recent is None:
        return None
    return await law_versions_db.insert_law_version(
        jurisdiction_ocdid, source_url, kind, recent.text_blob_id, recent.collected_at
    )


async def read_law_version(jurisdiction_ocdid: str, law_version_id: str) -> LawVersionText:
    version = await law_versions_db.get_law_version(jurisdiction_ocdid, law_version_id)
    if version is None:
        raise LawVersionNotFound(law_version_id)
    try:
        body = await blobs_service.read_blob(version.text_blob_id)
    except blobs_service.BlobNotFound:
        raise LawVersionNotFound(law_version_id)
    return LawVersionText(version=version, text=body.decode())
