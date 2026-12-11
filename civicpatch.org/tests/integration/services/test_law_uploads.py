"""A person's file for a law, against real Postgres: stored as a blob, logged, put on the place's next pipeline 1
run, and dropped from runs once removed or once the law has a new url. Only the bucket and Temporal are patched.

Isolation: sentinel state 'zz'; its laws, uploads, blobs, runs and activity are cleaned before and after each test.
"""

import hashlib
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

import database.issues as issues_db
import database.laws as laws_db
from core.pipeline_run_issues.issue import LawMissIssue, SourceBlockedIssue
from database.database import get_pool
from database.users import SYSTEM_USER_ID
from schemas.laws import LawSave
from services.governing_law import collector_config
from services.law_uploads import (
    EmptyFile,
    get_blocked_places,
    NoLink,
    NoUpload,
    PartOfALaw,
    UnknownLaw,
    read_law_upload_file,
    remove_law_upload,
    start_law_upload,
    upload_law,
    upload_law_by_link,
)
from services.laws import save_laws
from shared.schemas import Law, LawKind, SavedLaw
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_law_uploads/government"
_CHARTER = Law(kind=LawKind.CHARTER, url="https://library.municode.example/zz/charter")
_FILE = b"%PDF-1.4 the charter as a person saved it"
_NEWER_FILE = b"%PDF-1.4 the charter as amended"
_KEYS = [hashlib.sha256(body).hexdigest() for body in (_FILE, _NEWER_FILE)]
_DISPATCH_MODE = "local"
_START_WORKFLOW = "lib.temporal.client.start_collector_workflow"


async def _wipe():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM blobs WHERE key = ANY(%s)", (_KEYS,))
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    with patch("lib.storage.upload_bytes_to_storage"):
        yield
    await _wipe()


async def _charter() -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.insert_law(cur, _OCDID, _CHARTER, SYSTEM_USER_ID)
        await conn.commit()
    return law


async def _upload(law_id: str, body: bytes = _FILE):
    return await upload_law(_OCDID, law_id, body, "application/pdf", SYSTEM_USER_ID, _DISPATCH_MODE)


async def _upload_edits() -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT count(*) FROM activity WHERE jurisdiction_ocdid = %s AND changes::text LIKE '%%law_upload%%'", (_OCDID,)
        )
        row = await cur.fetchone()
    assert row is not None
    return row[0]


async def test_an_upload_is_stored_logged_and_starts_the_places_pipeline_1_run():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        uploaded = await _upload(law.id)

    assert uploaded.pipeline_run_id is not None
    start.assert_awaited_once_with(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _OCDID, uploaded.pipeline_run_id, _DISPATCH_MODE)
    assert (uploaded.upload.law_id, uploaded.upload.url, uploaded.upload.uploaded_by_user_id) == (law.id, law.url, SYSTEM_USER_ID)
    [told] = (await collector_config(_OCDID)).laws
    assert told.upload == uploaded.upload
    assert await _upload_edits() == 1
    with patch("lib.storage.download_bytes_from_storage", return_value=_FILE):
        file = await read_law_upload_file(uploaded.upload.id)
    assert (file.body, file.content_type) == (_FILE, "application/pdf")
    # Nonprod buckets expire objects while rows stay.
    with patch("lib.storage.download_bytes_from_storage", return_value=None), pytest.raises(NoUpload):
        await read_law_upload_file(uploaded.upload.id)


async def test_an_upload_while_a_run_is_going_is_kept_for_the_next_run():
    law = await _charter()
    await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        uploaded = await _upload(law.id)

    assert uploaded.pipeline_run_id is None
    start.assert_not_awaited()
    [told] = (await collector_config(_OCDID)).laws
    assert told.upload == uploaded.upload


async def test_a_run_is_told_the_newest_upload():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()):
        await _upload(law.id)
    await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    newer = await _upload(law.id, _NEWER_FILE)

    [told] = (await collector_config(_OCDID)).laws
    assert told.upload == newer.upload


async def test_a_new_url_for_the_law_leaves_its_upload_behind():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()):
        await _upload(law.id)
    await save_laws([LawSave(jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://zz.example/charter")], SYSTEM_USER_ID)

    [told] = (await collector_config(_OCDID)).laws
    assert told.upload is None


async def test_a_removed_upload_is_logged_and_the_next_run_reads_the_web():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()):
        await _upload(law.id)
    await remove_law_upload(_OCDID, law.id, SYSTEM_USER_ID)

    [told] = (await collector_config(_OCDID)).laws
    assert told.upload is None
    assert await _upload_edits() == 2
    with pytest.raises(NoUpload):
        await remove_law_upload(_OCDID, law.id, SYSTEM_USER_ID)


async def test_a_part_an_unknown_law_and_an_empty_file_are_refused_before_anything_is_stored():
    law = await _charter()
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, law, f"{law.url}/article-1", run_id)
        await conn.commit()

    with patch("services.blobs.store_blob", new=AsyncMock()) as store:
        with pytest.raises(PartOfALaw):
            await _upload(part.id)
        with pytest.raises(UnknownLaw):
            await _upload("00000000-0000-0000-0000-000000000000")
        with pytest.raises(EmptyFile):
            await _upload(law.id, b"")
    store.assert_not_awaited()


async def _send(link_id: str, token: str, body: bytes = _FILE):
    return await upload_law_by_link(link_id, token, body, "application/pdf", _DISPATCH_MODE)


async def test_a_link_uploads_the_file_once_as_the_maintainer_who_asked_for_it():
    law = await _charter()
    link = await start_law_upload(_OCDID, law.id, SYSTEM_USER_ID)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        uploaded = await _send(link.id, link.token)
        with pytest.raises(NoLink):
            await _send(link.id, link.token, _NEWER_FILE)

    assert (uploaded.upload.law_id, uploaded.upload.uploaded_by_user_id) == (law.id, SYSTEM_USER_ID)
    assert uploaded.pipeline_run_id is not None
    assert await _upload_edits() == 1


async def test_a_wrong_token_is_refused_and_leaves_the_link_for_the_right_one():
    law = await _charter()
    link = await start_law_upload(_OCDID, law.id, SYSTEM_USER_ID)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        with pytest.raises(NoLink):
            await _send(link.id, "a guess")
        uploaded = await _send(link.id, link.token)

    assert uploaded.upload.law_id == law.id


async def test_an_expired_link_is_refused_before_anything_is_stored():
    law = await _charter()
    link = await start_law_upload(_OCDID, law.id, SYSTEM_USER_ID)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE law_upload_links SET created_at = now() - interval '1 hour', expires_at = now() - interval '1 minute' "
            "WHERE id = %s::uuid",
            (link.id,),
        )
        await conn.commit()

    with pytest.raises(NoLink):
        await _send(link.id, link.token)
    assert await _upload_edits() == 0


async def test_an_empty_file_does_not_spend_the_link():
    law = await _charter()
    link = await start_law_upload(_OCDID, law.id, SYSTEM_USER_ID)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        with pytest.raises(EmptyFile):
            await _send(link.id, link.token, b"")
        uploaded = await _send(link.id, link.token)

    assert uploaded.upload.law_id == law.id


async def test_a_link_keeps_only_its_tokens_hash():
    law = await _charter()
    link = await start_law_upload(_OCDID, law.id, SYSTEM_USER_ID)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT token_sha256 FROM law_upload_links WHERE id = %s::uuid", (link.id,))
        row = await cur.fetchone()

    assert row == (hashlib.sha256(link.token.encode()).hexdigest(),)


async def test_no_link_is_made_for_a_part_of_a_law():
    law = await _charter()
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, law, f"{law.url}/article-1", run_id)
        await conn.commit()

    with pytest.raises(PartOfALaw):
        await start_law_upload(_OCDID, part.id, SYSTEM_USER_ID)


_BLOCKED = MissDetail(
    missing=Missing.CHARTER,
    tried=[
        TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED),
        TriedUrl(url="https://zz.example/charter", reason=TriedReason.NOT_THE_TARGET),
    ],
    skipped_urls=[],
)


async def test_a_states_blocked_places_come_with_the_urls_that_kept_pipeline_1_out_and_their_laws():
    law = await _charter()
    blocked_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(blocked_run, SourceBlockedIssue(data=_BLOCKED))
    missed_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(missed_run, LawMissIssue(data=_BLOCKED))

    places, total = await get_blocked_places("zz", limit=10, offset=0)

    assert total == 1
    assert [place.jurisdiction_ocdid for place in places] == [_OCDID]
    assert places[0].blocked == [TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED)]
    assert [saved.id for saved in places[0].laws] == [law.id]
