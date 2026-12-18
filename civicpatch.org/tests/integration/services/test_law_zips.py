"""Invariant: sentinel state 'zz'; its documents, links, laws, blobs, runs and activity are cleaned before and after
each test. Only the bucket and Temporal are patched."""

import hashlib
import io
import json
import zipfile
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

import database.laws as laws_db
from database.database import get_pool
from database.users import SYSTEM_USER_ID
from schemas.documents import DocumentDescription, DocumentKind, DocumentToUpload, ObtainedHow
from services.documents import add_document, add_document_by_link, get_documents, get_upload_link, start_uploads
from shared.schemas import Law, LawKind, SavedLaw
from shared.utils.law_zip import MANIFEST_NAME, ZipRefused
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_STATE = "ocd-jurisdiction/country:us/state:zz/government"
_STATUTE = Law(kind=LawKind.STATUTE, url="https://statutes.zz.example/toc.htm")
_CHAPTER = "III/41/41-mrg.htm"
_ENTRY = {
    "paths": [_CHAPTER],
    "source_url": "https://statutes.zz.example/III/41/41-mrg.htm",
    "title": "Title III",
    "chapter": "41",
    "heading": "Selectmen in Towns",
    "form_of_government": True,
    "form_of_government_quote": "The selectmen shall be chosen by ballot.",
}
_DISPATCH_MODE = "local"
_START_WORKFLOW = "lib.temporal.client.start_collector_workflow"
_ZIP_TYPE = "application/zip"


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


_GOOD = _zip({MANIFEST_NAME: json.dumps({"entries": [_ENTRY]}).encode(), _CHAPTER: b"<html>RSA 41:1</html>"})
_LACKS_ITS_CHAPTER = _zip({MANIFEST_NAME: json.dumps({"entries": [_ENTRY]}).encode()})
_KEYS = [hashlib.sha256(body).hexdigest() for body in (_GOOD, _LACKS_ITS_CHAPTER)]


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM upload_links WHERE jurisdiction_ocdid = %s", (_STATE,))
        await cur.execute("DELETE FROM jurisdiction_documents WHERE jurisdiction_ocdid = %s", (_STATE,))
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s", (_STATE,))
        await cur.execute("DELETE FROM blobs WHERE key = ANY(%s)", (_KEYS,))
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = %s", (_STATE,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_STATE,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_STATE,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_STATE, "zz", name="Zz State", level="state")
    with patch("lib.storage.upload_bytes_to_storage"):
        yield
    await _wipe()


async def _statute() -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.insert_law(cur, _STATE, _STATUTE, SYSTEM_USER_ID)
        await conn.commit()
    return law


def _text_of(law_id: str) -> DocumentDescription:
    return DocumentDescription(
        title="ZZ Revised Statutes, Title III", kind=DocumentKind.STATUTE, obtained_how=ObtainedHow.DOWNLOADED, law_id=law_id
    )


async def _send(link_id: str, token: str, body: bytes):
    link = await get_upload_link(link_id, token)
    return await add_document_by_link(link, token, body, _ZIP_TYPE, _DISPATCH_MODE)


async def test_a_bad_zip_by_link_stores_nothing_and_leaves_the_link_for_a_good_one_which_starts_the_states_run():
    law = await _statute()
    [link] = await start_uploads([DocumentToUpload(jurisdiction_ocdid=_STATE, description=_text_of(law.id))], SYSTEM_USER_ID)

    with pytest.raises(ZipRefused, match=f"lacks: {_CHAPTER}"):
        await _send(link.id, link.token, _LACKS_ITS_CHAPTER)
    assert await get_documents(_STATE) == []

    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        added = await _send(link.id, link.token, _GOOD)

    assert added.document.law_id == law.id
    start.assert_awaited_once_with(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _STATE, added.pipeline_run_id, _DISPATCH_MODE)


async def test_on_the_states_page_a_good_zip_is_the_statutes_text_and_a_bad_one_is_refused():
    law = await _statute()

    with pytest.raises(ZipRefused, match=f"lacks: {_CHAPTER}"):
        await add_document(_STATE, _text_of(law.id), _LACKS_ITS_CHAPTER, _ZIP_TYPE, SYSTEM_USER_ID, _DISPATCH_MODE)
    assert await get_documents(_STATE) == []

    with patch(_START_WORKFLOW, new=AsyncMock()):
        added = await add_document(_STATE, _text_of(law.id), _GOOD, _ZIP_TYPE, SYSTEM_USER_ID, _DISPATCH_MODE)

    assert [document.id for document in await get_documents(_STATE)] == [added.document.id]
