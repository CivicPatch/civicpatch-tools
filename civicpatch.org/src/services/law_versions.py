"""A law version: its text a blob, its row in `law_versions`, both reached
only through here so the pipeline never holds bucket credentials."""

from datetime import timedelta

import database.law_versions as law_versions_db
import database.laws as laws_db
import services.blobs as blobs_service
from core import law_versions
from pydantic import BaseModel
from shared.schemas import LawVersion


class LawVersionText(BaseModel):
    version: LawVersion
    text: str


# A batch reads the same statutes for every town: checked once a day is enough.
CHECKED_WITHIN = timedelta(days=1)


class UnknownLaw(Exception):
    pass


class NotPlainText(Exception):
    pass


class LawVersionNotFound(Exception):
    pass


async def store_law_version(
    law_id: str, source_url: str, text: str, file: bytes, file_content_type: str, pipeline_run_id: str
) -> LawVersion:
    """Refuses text that still carries HTML: the page it came from is the file. A text already stored keeps its
    first file, so a page whose bytes change daily around the same text stores nothing new."""
    if await laws_db.get_law_by_id(law_id) is None:
        raise UnknownLaw(law_id)
    if law_versions.carries_html(text):
        raise NotPlainText()
    text_blob = await blobs_service.store_blob(text.encode(), law_versions.CONTENT_TYPE)
    checked = await law_versions_db.touch_law_version(law_id, text_blob.id)
    if checked is not None:
        return checked
    file_blob = await blobs_service.store_blob(file, file_content_type)
    return await law_versions_db.insert_law_version(law_id, source_url, text_blob.id, file_blob.id, pipeline_run_id)


async def get_checked_law_version(law_id: str) -> LawVersion | None:
    """The law's version a run checked within the window, so this run asks the publisher nothing."""
    if await laws_db.get_law_by_id(law_id) is None:
        raise UnknownLaw(law_id)
    return await law_versions_db.get_checked_law_version(law_id, CHECKED_WITHIN)


async def read_law_version(law_version_id: str) -> LawVersionText:
    version = await law_versions_db.get_law_version(law_version_id)
    if version is None:
        raise LawVersionNotFound(law_version_id)
    try:
        body = await blobs_service.read_blob(version.text_blob_id)
    except blobs_service.BlobNotFound:
        raise LawVersionNotFound(law_version_id)
    return LawVersionText(version=version, text=body.decode())
