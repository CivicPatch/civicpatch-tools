"""A place's documents, against real Postgres: stored as a blob, tagged and logged; a law's text or a copy of a law's
url put on the place's next pipeline 1 run, and dropped from runs once removed or once the law has a new url; one-time
links; the blocked downloads of pipelines 1 and 3. Only the bucket and Temporal are patched.

Isolation: sentinel state 'zz'; its documents, links, laws, blobs, runs and activity are cleaned before and after each
test.
"""

import hashlib
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

import database.issues as issues_db
import database.laws as laws_db
from core.pipeline_run_issues.issue import LawMissIssue, SourceBlockedIssue
from database.blocked_downloads import LISTED_ISSUE_TYPES
from database.database import get_pool
from database.users import SYSTEM_USER_ID
from schemas.documents import DocumentDescription, DocumentKind, DocumentTag, DocumentToUpload, ObtainedHow
from schemas.laws import LawSave
from core.document_uploads import EmptyFile, PartOfALaw, UnknownLaw, UploadFacts
from services.documents import (
    NoDocument,
    NoLink,
    add_document,
    add_document_by_link,
    get_blocked_downloads,
    get_documents,
    get_upload_link,
    read_document_file,
    remove_document,
    start_uploads,
    token_hash,
)
from services.governing_law import collector_config
from services.laws import save_laws
from shared.schemas import Law, LawKind, LawPartLink, SavedLaw
from shared.utils.run_reports import MissDetail, Missing, TriedReason, TriedUrl
from shared.utils.statuses import PipelineRunKind
from tests.integration import factories

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_OCDID = "ocd-jurisdiction/country:us/state:zz/place:zz_documents/government"
_OTHER = "ocd-jurisdiction/country:us/state:zz/place:zz_documents_other/government"
_CHARTER = Law(kind=LawKind.CHARTER, url="https://library.municode.example/zz/charter")
_ROSTER_URL = "https://zz.example/council"
_FILE = b"%PDF-1.4 the charter as a person saved it"
_NEWER_FILE = b"%PDF-1.4 the charter as amended"
_KEYS = [hashlib.sha256(body).hexdigest() for body in (_FILE, _NEWER_FILE)]
_DISPATCH_MODE = "local"
_START_WORKFLOW = "lib.temporal.client.start_collector_workflow"


async def _wipe():
    places = [_OCDID, _OTHER]
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM upload_links WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM jurisdiction_documents WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM blobs WHERE key = ANY(%s)", (_KEYS,))
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await conn.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    await _wipe()
    await factories.seed_jurisdiction(_OCDID, "zz")
    await factories.seed_jurisdiction(_OTHER, "zz")
    with patch("lib.storage.upload_bytes_to_storage"):
        yield
    await _wipe()


async def _charter(ocdid: str = _OCDID) -> SavedLaw:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        law = await laws_db.insert_law(cur, ocdid, _CHARTER, SYSTEM_USER_ID)
        await conn.commit()
    return law


def _text_of(law_id: str) -> DocumentDescription:
    return DocumentDescription(
        title="ZZ town charter",
        kind=DocumentKind.CHARTER,
        obtained_how=ObtainedHow.DOWNLOADED,
        copy_of_url=_CHARTER.url,
        law_id=law_id,
        tags=frozenset({DocumentTag.SCANNED}),
    )


_ROSTER = DocumentDescription(
    title="ZZ town council", kind=DocumentKind.ROSTER, obtained_how=ObtainedHow.DOWNLOADED, copy_of_url=_ROSTER_URL
)


async def _add(description: DocumentDescription, body: bytes = _FILE, ocdid: str = _OCDID):
    return await add_document(ocdid, description, body, "application/pdf", SYSTEM_USER_ID, _DISPATCH_MODE)


async def _document_log() -> list[str]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """SELECT changes::text FROM activity WHERE jurisdiction_ocdid = %s
            AND changes::text LIKE '%%"field": "document"%%'""",
            (_OCDID,),
        )
        rows = await cur.fetchall()
    return [row[0] for row in rows]


async def _document_edits() -> int:
    return len(await _document_log())


async def test_a_laws_text_is_stored_tagged_logged_and_starts_the_places_pipeline_1_run():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        added = await _add(_text_of(law.id))

    assert added.pipeline_run_id is not None
    start.assert_awaited_once_with(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _OCDID, added.pipeline_run_id, _DISPATCH_MODE)
    document = added.document
    assert (document.law_id, document.tags, document.added_by_user_id) == (law.id, {DocumentTag.SCANNED}, SYSTEM_USER_ID)
    assert await get_documents(_OCDID) == [document]
    [told] = (await collector_config(_OCDID)).laws
    assert (told.text.id if told.text else None, told.url_copy.id if told.url_copy else None) == (document.id, document.id)
    [logged] = await _document_log()
    # Every signed-in user reads the log: it names the document, never what it says or where it came from.
    assert document.id in logged and document.title not in logged and _CHARTER.url not in logged
    with patch("lib.storage.download_bytes_from_storage", return_value=_FILE):
        file = await read_document_file(document.id)
    assert (file.body, file.content_type) == (_FILE, "application/pdf")
    # Nonprod buckets expire objects while rows stay.
    with patch("lib.storage.download_bytes_from_storage", return_value=None), pytest.raises(NoDocument):
        await read_document_file(document.id)


async def test_a_copy_of_a_law_url_from_another_place_is_read_for_the_law_and_starts_no_run_there():
    await _charter()
    elsewhere = DocumentDescription(
        title="ZZ charter, saved for a neighbour", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED,
        copy_of_url=_CHARTER.url,
    )
    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        added = await _add(elsewhere, ocdid=_OTHER)

    assert added.pipeline_run_id is None
    start.assert_not_awaited()
    [told] = (await collector_config(_OCDID)).laws
    assert (told.text, told.url_copy.id if told.url_copy else None) == (None, added.document.id)


async def test_a_roster_copy_is_kept_on_the_place_and_starts_no_law_run():
    await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        added = await _add(_ROSTER)

    assert added.pipeline_run_id is None
    start.assert_not_awaited()
    assert [document.id for document in await get_documents(_OCDID)] == [added.document.id]
    [told] = (await collector_config(_OCDID)).laws
    assert (told.text, told.url_copy) == (None, None)


async def test_a_laws_text_while_a_run_is_going_is_kept_for_the_next_run():
    law = await _charter()
    await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    with patch(_START_WORKFLOW, new=AsyncMock()) as start:
        added = await _add(_text_of(law.id))

    assert added.pipeline_run_id is None
    start.assert_not_awaited()
    [told] = (await collector_config(_OCDID)).laws
    assert told.text is not None and told.text.id == added.document.id


async def test_a_run_is_told_the_newest_text():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()):
        await _add(_text_of(law.id))
    await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    newer = await _add(_text_of(law.id), _NEWER_FILE)

    [told] = (await collector_config(_OCDID)).laws
    assert told.text is not None and told.text.id == newer.document.id


async def test_a_new_url_for_the_law_leaves_its_text_behind():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()):
        await _add(_text_of(law.id))
    await save_laws([LawSave(jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://zz.example/charter")], SYSTEM_USER_ID)

    [told] = (await collector_config(_OCDID)).laws
    assert (told.text, told.url_copy) == (None, None)
    assert [document.law_id for document in await get_documents(_OCDID)] == [None]


async def test_a_removed_document_is_logged_and_the_next_run_reads_the_web():
    law = await _charter()
    with patch(_START_WORKFLOW, new=AsyncMock()):
        added = await _add(_text_of(law.id))
    await remove_document(_OCDID, added.document.id, SYSTEM_USER_ID)

    [told] = (await collector_config(_OCDID)).laws
    assert (told.text, told.url_copy) == (None, None)
    assert await get_documents(_OCDID) == []
    assert await _document_edits() == 2
    with pytest.raises(NoDocument):
        await remove_document(_OCDID, added.document.id, SYSTEM_USER_ID)


async def test_a_copy_tagged_partial_or_draft_is_never_read_for_the_law():
    await _charter()
    for tag in (DocumentTag.PARTIAL, DocumentTag.DRAFT):
        tagged = DocumentDescription(
            title="ZZ charter, some articles", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED,
            copy_of_url=_CHARTER.url, tags=frozenset({tag}),
        )
        with patch(_START_WORKFLOW, new=AsyncMock()):
            await _add(tagged)

    [told] = (await collector_config(_OCDID)).laws
    assert told.url_copy is None


_ZD_STATE = "ocd-jurisdiction/country:us/state:zd/government"
_ZD_PLACE = "ocd-jurisdiction/country:us/state:zd/place:zd_documents/government"


async def _wipe_zd() -> None:
    places = [_ZD_STATE, _ZD_PLACE]
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM jurisdiction_documents WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM laws WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM pipeline_runs WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = ANY(%s)", (places,))
        await conn.commit()


async def test_a_copy_of_a_state_laws_url_added_on_the_place_starts_no_run_of_the_places():
    # Its own sentinel state 'zd': a state row in 'zz' would race the other tests that seed one.
    await _wipe_zd()
    try:
        await factories.seed_jurisdiction(_ZD_STATE, "zd")
        await factories.seed_jurisdiction(_ZD_PLACE, "zd")
        statutes = await _charter(_ZD_STATE)
        copy = DocumentDescription(
            title="ZD statutes", kind=DocumentKind.STATUTE, obtained_how=ObtainedHow.DOWNLOADED, copy_of_url=statutes.url
        )
        with patch(_START_WORKFLOW, new=AsyncMock()) as start:
            added = await _add(copy, ocdid=_ZD_PLACE)
    finally:
        await _wipe_zd()

    assert added.pipeline_run_id is None
    start.assert_not_awaited()


async def test_another_places_document_is_not_removed_through_this_place():
    with patch(_START_WORKFLOW, new=AsyncMock()):
        added = await _add(_ROSTER, ocdid=_OTHER)

    with pytest.raises(NoDocument):
        await remove_document(_OCDID, added.document.id, SYSTEM_USER_ID)
    assert [document.id for document in await get_documents(_OTHER)] == [added.document.id]


async def test_a_part_a_copy_of_a_parts_url_an_unknown_or_another_places_law_and_an_empty_file_are_refused_before_anything_is_stored():
    law = await _charter()
    elsewhere = await _charter(_OTHER)
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, law, LawPartLink(url=f"{law.url}/article-1", name="Article 1"), 1, run_id)
        await conn.commit()

    copy_of_a_part = DocumentDescription(
        title="Article 1", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED, copy_of_url=part.url
    )
    with patch("services.blobs.store_blob", new=AsyncMock()) as store:
        with pytest.raises(PartOfALaw):
            await _add(_text_of(part.id))
        with pytest.raises(PartOfALaw, match="whole text"):
            await _add(copy_of_a_part)
        with pytest.raises(UnknownLaw):
            await _add(_text_of("00000000-0000-0000-0000-000000000000"))
        with pytest.raises(UnknownLaw):
            await _add(_text_of(elsewhere.id))
        with pytest.raises(EmptyFile):
            await _add(_text_of(law.id), b"")
    store.assert_not_awaited()


async def _links(*descriptions: DocumentDescription):
    return await start_uploads(
        [DocumentToUpload(jurisdiction_ocdid=_OCDID, description=description) for description in descriptions], SYSTEM_USER_ID
    )


async def _send(link_id: str, token: str, body: bytes = _FILE):
    link = await get_upload_link(link_id, token)
    return await add_document_by_link(link, token, body, "application/pdf", _DISPATCH_MODE)


async def _link_count() -> int:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT count(*) FROM upload_links WHERE jurisdiction_ocdid = %s", (_OCDID,))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


async def _expire(link_id: str) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "UPDATE upload_links SET created_at = now() - interval '1 hour', expires_at = now() - interval '1 minute' "
            "WHERE id = %s::uuid",
            (link_id,),
        )
        await conn.commit()


async def test_one_batch_sends_a_laws_text_for_pipeline_1_and_a_roster_copy_for_pipeline_3_each_once():
    law = await _charter()
    text_link, roster_link = await _links(_text_of(law.id), _ROSTER)
    with patch(_START_WORKFLOW, new=AsyncMock()):
        text = await _send(text_link.id, text_link.token)
        roster = await _send(roster_link.id, roster_link.token, _NEWER_FILE)
        with pytest.raises(NoLink):
            await _send(text_link.id, text_link.token, _NEWER_FILE)

    assert (text.document.law_id, text.document.added_by_user_id, text.document.tags) == (law.id, SYSTEM_USER_ID, {DocumentTag.SCANNED})
    assert text.pipeline_run_id is not None
    assert (roster.document.kind, roster.document.copy_of_url, roster.pipeline_run_id) == (DocumentKind.ROSTER, _ROSTER_URL, None)
    assert [link.title for link in (text_link, roster_link)] == ["ZZ town charter", "ZZ town council"]
    assert await _document_edits() == 2


async def test_a_law_removed_while_its_text_is_sent_saves_nothing_and_leaves_the_link_working():
    law = await _charter()
    [link] = await _links(_text_of(law.id))
    checked = await get_upload_link(link.id, link.token)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM laws WHERE id = %s::uuid", (law.id,))
        await conn.commit()

    # The law was there when the link was checked; gone by the time the row is written.
    facts_when_checked = UploadFacts(law=law, part_at_copy_url=None)
    with patch("services.documents._upload_facts", new=AsyncMock(return_value=facts_when_checked)), pytest.raises(UnknownLaw):
        await add_document_by_link(checked, link.token, _FILE, "application/pdf", _DISPATCH_MODE)

    assert await get_documents(_OCDID) == []
    assert (await get_upload_link(link.id, link.token)).id == link.id


async def test_a_wrong_token_is_refused_and_leaves_the_link_for_the_right_one():
    [link] = await _links(_ROSTER)
    with pytest.raises(NoLink):
        await _send(link.id, "a guess")
    added = await _send(link.id, link.token)

    assert added.document.title == _ROSTER.title


async def test_an_expired_link_is_refused_before_anything_is_stored():
    [link] = await _links(_ROSTER)
    await _expire(link.id)

    with pytest.raises(NoLink):
        await _send(link.id, link.token)
    assert await _document_edits() == 0


async def test_an_empty_file_does_not_spend_the_link():
    [link] = await _links(_ROSTER)
    with pytest.raises(EmptyFile):
        await _send(link.id, link.token, b"")
    added = await _send(link.id, link.token)

    assert added.document.title == _ROSTER.title


async def test_a_link_keeps_only_its_tokens_hash():
    [link] = await _links(_ROSTER)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT token_hash FROM upload_links WHERE id = %s::uuid", (link.id,))
        row = await cur.fetchone()

    assert row == (token_hash(link.token),)
    assert link.token not in row[0]


async def test_a_save_that_fails_halfway_leaves_the_link_working():
    [link] = await _links(_ROSTER)
    checked = await get_upload_link(link.id, link.token)
    with patch("services.documents.laws_service.record_law_change", new=AsyncMock(side_effect=RuntimeError("down"))):
        with pytest.raises(RuntimeError):
            await add_document_by_link(checked, link.token, _FILE, "application/pdf", _DISPATCH_MODE)
    added = await _send(link.id, link.token)

    assert added.document.title == _ROSTER.title
    assert await get_documents(_OCDID) == [added.document]
    assert await _document_edits() == 1


async def test_two_sends_checked_at_once_save_only_one_file():
    [link] = await _links(_ROSTER)
    first = await get_upload_link(link.id, link.token)
    second = await get_upload_link(link.id, link.token)
    await add_document_by_link(first, link.token, _FILE, "application/pdf", _DISPATCH_MODE)
    with pytest.raises(NoLink):
        await add_document_by_link(second, link.token, _NEWER_FILE, "application/pdf", _DISPATCH_MODE)

    assert len(await get_documents(_OCDID)) == 1
    assert await _document_edits() == 1


async def test_making_links_deletes_the_expired_ones():
    [expired] = await _links(_ROSTER)
    await _expire(expired.id)

    [fresh] = await _links(_ROSTER)

    assert await _link_count() == 1
    assert (await get_upload_link(fresh.id, fresh.token)).id == fresh.id


async def test_a_batch_with_a_part_of_a_law_makes_no_link_at_all():
    law = await _charter()
    run_id = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        part = await laws_db.insert_part(cur, law, LawPartLink(url=f"{law.url}/article-1", name="Article 1"), 1, run_id)
        await conn.commit()

    with pytest.raises(PartOfALaw):
        await _links(_ROSTER, _text_of(part.id))
    assert await _link_count() == 0


_BLOCKED = MissDetail(
    missing=Missing.LAW,
    tried=[
        TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED),
        TriedUrl(url="https://zz.example/charter", reason=TriedReason.NOT_THE_TARGET),
    ],
    skipped_urls=[],
)
_ROSTER_BLOCKED = MissDetail(
    missing=Missing.ROSTER, tried=[TriedUrl(url=_ROSTER_URL, reason=TriedReason.REFUSED)], skipped_urls=[]
)


async def test_a_states_blocked_downloads_list_each_pipelines_urls_that_kept_it_out_and_the_places_laws():
    law = await _charter()
    blocked_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(blocked_run, SourceBlockedIssue(data=_BLOCKED))
    missed_run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(missed_run, LawMissIssue(data=_BLOCKED))
    roster_run = await factories.start_run(_OCDID, kind=PipelineRunKind.PEOPLE_COLLECTOR)
    await issues_db.upsert_issue(roster_run, SourceBlockedIssue(data=_ROSTER_BLOCKED))

    downloads, total = await get_blocked_downloads("zz", LISTED_ISSUE_TYPES, limit=10, offset=0)

    assert total == 2
    assert [(download.jurisdiction_ocdid, download.pipeline_kind) for download in downloads] == [
        (_OCDID, PipelineRunKind.GOVERNING_LAW_COLLECTOR),
        (_OCDID, PipelineRunKind.PEOPLE_COLLECTOR),
    ]
    assert [download.blocked for download in downloads] == [
        [TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED)],
        [TriedUrl(url=_ROSTER_URL, reason=TriedReason.REFUSED)],
    ]
    assert [saved.id for saved in downloads[0].laws] == [law.id]


async def test_a_place_missing_a_kind_of_law_it_must_have_is_listed_with_nothing_that_kept_it_out():
    run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    missing = MissDetail(missing=Missing.LAW, tried=[], skipped_urls=[], missing_kinds=[LawKind.CHARTER])
    await issues_db.upsert_issue(run, LawMissIssue(data=missing))

    [download], total = await get_blocked_downloads("zz", LISTED_ISSUE_TYPES, limit=10, offset=0)

    assert total == 1
    assert (download.blocked, download.missing_kinds) == ([], [LawKind.CHARTER])


async def test_a_place_blocked_on_several_runs_is_listed_once_with_its_newest_issue():
    await _charter()
    newest = MissDetail(missing=Missing.LAW, tried=[TriedUrl(url=_CHARTER.url, reason=TriedReason.CHALLENGED)], skipped_urls=[])
    for detail in (_BLOCKED, newest):
        run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
        await issues_db.upsert_issue(run, SourceBlockedIssue(data=detail))

    downloads, total = await get_blocked_downloads("zz", LISTED_ISSUE_TYPES, limit=10, offset=0)

    assert total == 1
    assert [download.missing for download in downloads] == [Missing.LAW]


@pytest.mark.parametrize(
    "kind,detail",
    [(PipelineRunKind.GOVERNING_LAW_COLLECTOR, _BLOCKED), (PipelineRunKind.PEOPLE_COLLECTOR, _ROSTER_BLOCKED)],
)
async def test_a_blocked_download_says_since_when_and_for_how_many_runs_since_its_pipelines_last_clean_one(kind, detail):
    pool = await get_pool()
    runs = [await factories.start_run(_OCDID, kind=kind) for _ in range(4)]
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("UPDATE pipeline_runs SET finished_at = now() WHERE id = ANY(%s::uuid[])", (runs,))
        await conn.commit()
    failed_before_clean, _clean, first_since, second_since = runs
    for run in (failed_before_clean, first_since, second_since):
        await issues_db.upsert_issue(run, SourceBlockedIssue(data=detail))
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT created_at FROM pipeline_runs WHERE id = %s::uuid", (first_since,))
        row = await cur.fetchone()
    assert row is not None

    [download], _ = await get_blocked_downloads("zz", LISTED_ISSUE_TYPES, limit=10, offset=0)

    assert (download.failing.since, download.failing.runs) == (row[0], 2)


async def test_an_inactive_place_is_not_listed():
    run = await factories.start_run(_OCDID, kind=PipelineRunKind.GOVERNING_LAW_COLLECTOR)
    await issues_db.upsert_issue(run, SourceBlockedIssue(data=_BLOCKED))
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("UPDATE jurisdictions SET status = 'inactive' WHERE jurisdiction_ocdid = %s", (_OCDID,))
        await conn.commit()

    assert await get_blocked_downloads("zz", LISTED_ISSUE_TYPES, limit=10, offset=0) == ([], 0)
