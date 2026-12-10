"""A whole governing_law_collector run through the engine, with its edges faked: the fetcher, the two model calls
and cp.org. What is under test is each law's walk from its table of contents to stored versions or an issue."""

from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from runners.engine import run_pipeline, terminal_states
from runners.pipeline01_governing_law_collector.fetchers import RefusedByHost
from runners.pipeline01_governing_law_collector.main import MACHINE
from runners.pipeline01_governing_law_collector.pick import LinkIds
from runners.pipeline01_governing_law_collector.schemas import (
    FetchedPage,
    GoverningLawCollectorConfig,
    GoverningLawCollectorContext,
    GoverningLawCollectorData,
)
from runners.pipeline01_governing_law_collector.transitions.graph import GOVERNING_LAW_COLLECTOR_TRANSITIONS
from runners.pipeline01_governing_law_collector.transitions.main import TRANSITION_MAP
from services.open_router.decisions import ChoiceAnswer
from shared.schemas import LawKind, SavedLaw
from shared.utils.run_reports import TriedReason, TriedUrl
from shared.utils.statuses import TERMINAL_PIPELINE_RUN_STATUSES, PipelineRunStatus

pytestmark = pytest.mark.unit

MAIN = "runners.pipeline01_governing_law_collector.transitions.main"
COLLECTOR = "runners.pipeline01_governing_law_collector"
_OCDID = "ocd-jurisdiction/country:us/state:vt/place:stowe/government"
_STATE = "ocd-jurisdiction/country:us/state:vt/government"
_CHARTER = SavedLaw(id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://stowe.gov/charter")
_STATUTES = SavedLaw(id="statutes-1", jurisdiction_ocdid=_STATE, kind=LawKind.STATUTE, url="https://vt.gov/statutes/title-24")
_PARTS = [f"{_STATUTES.url}/chapter-{n}" for n in (1, 2, 3)]
_CHARTER_TEXT = "# Charter of the Town of Stowe\n\n" + "§ 1. Corporate existence retained. " * 40
_STATUTE_TEXT = "# Title 24 Vermont Statutes\n\n" + "§ 1. Municipal government. " * 40

Pages = Dict[str, FetchedPage | Exception]


def _html(url: str, body: str) -> FetchedPage:
    return FetchedPage(url=url, content_type="text/html", body=f"<html><body><article>{body}</article></body></html>".encode(), by_browser=False)


def _links(urls: List[str]) -> str:
    return "".join(f'<p><a href="{url}">Chapter {n}</a></p>' for n, url in enumerate(urls, 1))


def _site(pages: Pages) -> AsyncMock:
    async def fetch(url: str, by_browser: bool) -> FetchedPage:
        page = pages[url]
        if isinstance(page, Exception):
            raise page
        return page

    return AsyncMock(side_effect=fetch)


def _context(laws: List[SavedLaw]) -> GoverningLawCollectorContext:
    return GoverningLawCollectorContext(
        pipeline_run_id="run-1",
        current_state=PipelineRunStatus.INIT,
        data=GoverningLawCollectorData(
            jurisdiction_ocdid=_OCDID, config=GoverningLawCollectorConfig(name="Stowe town", laws=laws)
        ),
    )


def _saved_part(_client, law_id: str, url: str, run_id: str) -> SavedLaw:
    return SavedLaw(id=f"part:{url}", jurisdiction_ocdid=_STATE, kind=LawKind.STATUTE, url=url, pipeline_run_id=run_id, part_of_law_id=law_id)


async def _run(
    laws: List[SavedLaw], pages: Pages, choice: str, picked: List[str] | None = None, checked: Dict[str, str] | None = None
) -> tuple[GoverningLawCollectorContext, MagicMock]:
    """`choice` is what the check names every table of contents; `checked` maps a part's id to a version a run
    checked within a day."""
    stored = iter(f"version-{n}" for n in range(1, 10))
    checked = checked or {}
    api = MagicMock()
    api.get_checked_law_version = AsyncMock(side_effect=lambda _client, law_id: {"id": checked[law_id]} if law_id in checked else None)
    api.save_part = AsyncMock(side_effect=_saved_part)
    api.store_law_version = AsyncMock(side_effect=lambda *_: {"id": next(stored)})
    engine_api = MagicMock()
    engine_api.fetch_pipeline_run_status = AsyncMock(return_value=PipelineRunStatus.RUNNING)
    engine_api.update_pipeline_run_status = AsyncMock()
    engine_api.submit_job_artifacts = AsyncMock(return_value=MagicMock(is_success=True))
    choose = AsyncMock(return_value=ChoiceAnswer(choice=choice, confidence=0.9))
    ask = AsyncMock(return_value=LinkIds(links=picked or []))
    with patch(f"{MAIN}.civicpatch_api", api), patch("runners.engine.civicpatch_api", engine_api), patch(
        "runners.engine.log_system_usage"
    ), patch(f"{COLLECTOR}.read.fetchers.fetch", new=_site(pages)), patch(f"{COLLECTOR}.law_check.decisions.choose", new=choose), patch(
        f"{COLLECTOR}.pick.llm.run_prompt", new=ask
    ), patch("utils.request_utils.asyncio.sleep", new=AsyncMock()):
        context = await run_pipeline(_context(laws), MagicMock(), MACHINE, AsyncMock())
    return context, api


def test_the_graph_ends_where_every_run_ends_and_every_state_has_a_handler():
    before_the_engine = {PipelineRunStatus.PENDING, PipelineRunStatus.RUNNING}
    handled = {state for state, allowed in GOVERNING_LAW_COLLECTOR_TRANSITIONS.items() if allowed and state not in before_the_engine}

    assert set(terminal_states(GOVERNING_LAW_COLLECTOR_TRANSITIONS)) == set(TERMINAL_PIPELINE_RUN_STATUSES)
    assert set(TRANSITION_MAP) == handled


@pytest.mark.asyncio
async def test_a_charter_with_no_parts_is_stored_whole_with_its_file_under_its_law():
    page = _html(_CHARTER.url, _CHARTER_TEXT)
    context, api = await _run([_CHARTER], {_CHARTER.url: page}, choice="charter")

    assert context.current_state == PipelineRunStatus.SUCCESS
    law_id, source_url, text, file, file_content_type = api.store_law_version.await_args.args[1:6]
    assert (law_id, source_url, file, file_content_type) == (_CHARTER.id, _CHARTER.url, page.body, "text/html")
    assert "<" not in text and "Corporate existence retained" in text
    api.save_part.assert_not_awaited()
    assert context.data.law_version_ids == ["version-1"]
    assert context.data.tried == []


@pytest.mark.asyncio
async def test_statute_parts_are_saved_read_once_a_day_and_a_refused_part_is_tried_with_why():
    pages: Pages = {
        _STATUTES.url: _html(_STATUTES.url, _STATUTE_TEXT + _links(_PARTS)),
        _PARTS[1]: _html(_PARTS[1], _STATUTE_TEXT),
        _PARTS[2]: RefusedByHost(_PARTS[2], 404),
    }

    context, api = await _run([_STATUTES], pages, choice="statute", checked={f"part:{_PARTS[0]}": "checked-1"})

    assert [call.args[2] for call in api.save_part.await_args_list] == _PARTS
    assert [call.args[1] for call in api.store_law_version.await_args_list] == [f"part:{_PARTS[1]}"]
    assert api.store_law_version.await_args.args[4] == pages[_PARTS[1]].body
    assert context.data.law_version_ids == ["checked-1", "version-1"]
    assert context.data.tried == [TriedUrl(url=_PARTS[2], reason=TriedReason.REFUSED)]


@pytest.mark.asyncio
async def test_a_host_that_refuses_a_part_is_asked_for_no_more_of_the_laws_parts():
    pages: Pages = {
        _STATUTES.url: _html(_STATUTES.url, _STATUTE_TEXT + _links(_PARTS)),
        _PARTS[0]: RefusedByHost(_PARTS[0], 403, challenged=True),
    }

    context, api = await _run([_STATUTES], pages, choice="statute")

    assert [call.args[2] for call in api.save_part.await_args_list] == _PARTS[:1]
    api.store_law_version.assert_not_awaited()
    assert context.data.tried == [TriedUrl(url=_PARTS[0], reason=TriedReason.CHALLENGED)]


@pytest.mark.asyncio
async def test_a_refused_table_of_contents_is_tried_and_nothing_is_stored():
    context, api = await _run([_CHARTER], {_CHARTER.url: RefusedByHost(_CHARTER.url, 404)}, choice="charter")

    assert context.data.tried == [TriedUrl(url=_CHARTER.url, reason=TriedReason.REFUSED)]
    assert context.data.blocked
    api.store_law_version.assert_not_awaited()
    assert context.current_state == PipelineRunStatus.SUCCESS


@pytest.mark.asyncio
async def test_a_page_that_is_not_the_law_it_was_saved_as_is_tried_and_the_other_law_is_stored():
    pages: Pages = {_CHARTER.url: _html(_CHARTER.url, _CHARTER_TEXT), _STATUTES.url: _html(_STATUTES.url, _STATUTE_TEXT)}

    context, _ = await _run([_CHARTER, _STATUTES], pages, choice="statute")

    assert context.data.tried == [TriedUrl(url=_CHARTER.url, reason=TriedReason.NOT_THE_TARGET)]
    assert context.data.law_version_ids == ["version-1"]


@pytest.mark.asyncio
async def test_a_model_pick_of_every_link_is_trusted():
    chapters = [f"https://stowe.gov/laws/chapter-{n}" for n in (1, 2, 3)]
    pages: Pages = {_CHARTER.url: _html(_CHARTER.url, _CHARTER_TEXT + _links(chapters))}
    pages.update({url: _html(url, _CHARTER_TEXT) for url in chapters})

    context, api = await _run([_CHARTER], pages, choice="charter", picked=["L0000", "L0001", "L0002"])

    assert [call.args[2] for call in api.save_part.await_args_list] == chapters
    assert context.data.tried == []


@pytest.mark.asyncio
async def test_a_sites_overview_of_its_codes_is_tried_not_stored_as_the_law():
    overview = SavedLaw(id="code-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://codelibrary.amlegal.com/codes/stowevt/latest/overview")
    pages: Pages = {overview.url: _html(overview.url, _CHARTER_TEXT)}

    context, api = await _run([overview], pages, choice="code")

    assert context.data.tried == [TriedUrl(url=overview.url, reason=TriedReason.PARTS_UNPICKED)]
    api.store_law_version.assert_not_awaited()


_ECODE360 = SavedLaw(id="code-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CODE, url="https://ecode360.com/ST1234")
_ECODE360_TOC = "https://ecode360.com/toc/ST1234"


def _json(url: str, body: bytes) -> FetchedPage:
    return FetchedPage(url=url, content_type="application/json", body=body, by_browser=False)


@pytest.mark.asyncio
async def test_an_ecode360_code_listing_no_chapters_is_tried_not_stored_as_the_law():
    pages: Pages = {_ECODE360.url: _html(_ECODE360.url, _CHARTER_TEXT), _ECODE360_TOC: _json(_ECODE360_TOC, b'{"children": []}')}

    context, api = await _run([_ECODE360], pages, choice="code")

    assert context.data.tried == [TriedUrl(url=_ECODE360.url, reason=TriedReason.PARTS_UNPICKED)]
    api.store_law_version.assert_not_awaited()


@pytest.mark.asyncio
async def test_an_ecode360_listing_that_is_not_its_json_contents_is_tried_as_unread():
    pages: Pages = {_ECODE360.url: _html(_ECODE360.url, _CHARTER_TEXT), _ECODE360_TOC: _json(_ECODE360_TOC, b"<html>busy</html>")}

    context, api = await _run([_ECODE360], pages, choice="code")

    assert context.data.tried == [TriedUrl(url=_ECODE360.url, reason=TriedReason.FAILED)]
    api.store_law_version.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_page_a_site_reads_whole_is_stored_whole():
    chapter = SavedLaw(id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/003")
    pages: Pages = {chapter.url: _html(chapter.url, _CHARTER_TEXT)}

    context, api = await _run([chapter], pages, choice="charter")

    api.save_part.assert_not_awaited()
    assert api.store_law_version.await_args.args[1] == chapter.id
    assert context.data.tried == []
