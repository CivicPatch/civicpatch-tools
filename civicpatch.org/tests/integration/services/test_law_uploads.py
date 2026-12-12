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
from schemas.laws import LawSave, LawToUpload
from services.governing_law import collector_config
from services.law_uploads import (
    EmptyFile,
    get_blocked_places,
    get_law_upload_link,
    NoLink,
    NoUpload,
    PartOfALaw,
    UnknownLaw,
    read_law_upload_file,
    remove_law_upload,
    start_law_uploads,
    token_hash,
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


async def _links(*law_ids: str):
    return await start_law_uploads([LawToUpload(jurisdiction_ocdid=_OCDID, law_id=law_id) for law_id in law_ids], SYSTEM_USER_ID)


async def _send(link_id: str, token: str, body: bytes = _FILE):
    link = await get_law_upload_link(link_id, token)
    return await upload_law_by_link(link, token, body, "application/pdf", _DISPATCH_MODE)


async def _link_count(law_id: str) -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT count(*) FROM law_upload_links WHERE law_id = %s::uuid", (law_id,))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


async def test_a_link_uploads_the_file_once_as_the_maintainer_who_asked_for_it():
    law = await _charter()
    [link] = await _links(law.id)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        uploaded = await _send(link.id, link.token)
        with pytest.raises(NoLink):
            await _send(link.id, link.token, _NEWER_FILE)

    assert (uploaded.upload.law_id, uploaded.upload.uploaded_by_user_id) == (law.id, SYSTEM_USER_ID)
    assert uploaded.pipeline_run_id is not None
    assert await _upload_edits() == 1


async def test_a_wrong_token_is_refused_and_leaves_the_link_for_the_right_one():
    law = await _charter()
    [link] = await _links(law.id)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        with pytest.raises(NoLink):
            await _send(link.id, "a guess")
        uploaded = await _send(link.id, link.token)

    assert uploaded.upload.law_id == law.id


async def test_an_expired_link_is_refused_before_anything_is_stored():
    law = await _charter()
    [link] = await _links(law.id)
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
    [link] = await _links(law.id)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        with pytest.raises(EmptyFile):
            await _send(link.id, link.token, b"")
        uploaded = await _send(link.id, link.token)

    assert uploaded.upload.law_id == law.id


async def test_a_link_keeps_only_its_tokens_hash():
    law = await _charter()
    [link] = await _links(law.id)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT token_hash FROM law_upload_links WHERE id = %s::uuid", (link.id,))
        row = await cur.fetchone()

    assert row == (token_hash(link.token),)
    assert link.token not in row[0]


async def test_a_save_that_fails_halfway_leaves_the_link_working():
    law = await _charter()
    [link] = await _links(law.id)
    checked = await get_law_upload_link(link.id, link.token)
    with patch("services.law_uploads.laws_service.record_law_change", new=AsyncMock(side_effect=RuntimeError("down"))):
        with pytest.raises(RuntimeError):
            await upload_law_by_link(checked, link.token, _FILE, "application/pdf", _DISPATCH_MODE)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        uploaded = await _send(link.id, link.token)

    assert uploaded.upload.law_id == law.id
    assert await _upload_edits() == 1


async def test_two_sends_checked_at_once_save_only_one_file():
    law = await _charter()
    [link] = await _links(law.id)
    first = await get_law_upload_link(link.id, link.token)
    second = await get_law_upload_link(link.id, link.token)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        await upload_law_by_link(first, link.token, _FILE, "application/pdf", _DISPATCH_MODE)
        with pytest.raises(NoLink):
            await upload_law_by_link(second, link.token, _NEWER_FILE, "application/pdf", _DISPATCH_MODE)

    assert await _upload_edits() == 1


async def test_making_links_deletes_the_expired_ones():
    law = await _charter()
    [expired] = await _links(law.id)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE law_upload_links SET created_at = now() - interval '1 hour', expires_at = now() - interval '1 minute' "
            "WHERE id = %s::uuid",
            (expired.id,),
        )
        await conn.commit()

    [fresh] = await _links(law.id)

    assert await _link_count(law.id) == 1
    assert (await get_law_upload_link(fresh.id, fresh.token)).id == fresh.id


async def test_a_batch_with_a_part_of_a_law_makes_no_link_at_all():
    law = await _charter()
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, law, f"{law.url}/article-1", run_id)
        await conn.commit()

    with pytest.raises(PartOfALaw):
        await _links(law.id, part.id)
    assert await _link_count(law.id) == 0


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


async def test_a_place_blocked_on_several_runs_is_listed_once_with_its_newest_issue():
    await _charter()
    newest = MissDetail(missing=Missing.LAW, tried=[TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED)], skipped_urls=[])
    for detail in (_BLOCKED, newest):
        run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
        await issues_db.upsert_issue(run, SourceBlockedIssue(data=detail))

    places, total = await get_blocked_places("zz", limit=10, offset=0)

    assert total == 1
    assert [place.missing for place in places] == [Missing.LAW]


async def test_an_inactive_place_is_not_listed():
    run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(run, SourceBlockedIssue(data=_BLOCKED))
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("UPDATE jurisdictions SET status = 'inactive' WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()

    assert await get_blocked_places("zz", limit=10, offset=0) == ([], 0)


async def test_a_batch_makes_one_link_per_law_each_working_for_its_own_law():
    charter = await _charter()
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        code = await laws_db.insert_law(cur, _OCDID, Law(kind=LawKind.CODE, url="https://ecode360.example/ZZ1"), SYSTEM_USER_ID)
        await conn.commit()

    links = await _links(charter.id, code.id)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        uploads = [await _send(link.id, link.token, body) for link, body in zip(links, (_FILE, _NEWER_FILE))]

    assert [link.law_id for link in links] == [charter.id, code.id]
    assert [uploaded.upload.law_id for uploaded in uploads] == [charter.id, code.id]
