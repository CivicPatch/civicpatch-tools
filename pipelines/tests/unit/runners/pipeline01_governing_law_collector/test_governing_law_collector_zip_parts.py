import io
import json
import zipfile
from typing import Dict

import pytest
from converters.page import FetchedPage
from runners.pipeline01_governing_law_collector import zip_parts
from runners.pipeline01_governing_law_collector.schemas import ReadPage, ZippedPart
from shared.schemas import DocumentFile, LawPartLink
from shared.utils.law_zip import MANIFEST_NAME, LawZipManifest
from shared.utils.run_reports import TriedReason, TriedUrl
from shared.utils.statuses import PipelineRunStatus
from tests.unit.runners.pipeline01_governing_law_collector.test_governing_law_collector_run import (
    _STATUTES,
    _html,
    _listed,
    _run,
    _uploaded,
)

pytestmark = pytest.mark.unit

_HOST = "https://gc.nh.gov/rsa/html"
_CHAPTER_24 = "II/24/24-mrg.htm"
_CHAPTER_31 = "III/31/31-mrg.htm"
_SECTION_41_1 = "III/41/41-1.htm"
_SECTION_41_2 = "III/41/41-2.pdf"


def _entry(paths: list[str], chapter: str, mark: bool) -> dict:
    return {
        "paths": paths,
        "source_url": f"{_HOST}/{paths[0]}",
        "title": "Title III",
        "chapter": chapter,
        "heading": f"Chapter {chapter}",
        "form_of_government": mark,
    }


_ENTRIES = [
    _entry([_CHAPTER_31], "31", mark=False),
    _entry([_CHAPTER_24], "24", mark=True),
]


def _page(text: str) -> bytes:
    return _html("https://unused", f"RSA {text}. " + "The selectmen shall be elected. " * 40).body


def _zip(files: Dict[str, bytes], entries: list[dict]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(MANIFEST_NAME, json.dumps({"entries": entries}))
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


def _manifest(entries: list[dict]) -> LawZipManifest:
    return LawZipManifest.model_validate({"entries": entries})


def test_each_entrys_files_come_in_its_order_typed_by_their_suffix_under_its_source_url():
    sections = _entry([_SECTION_41_1, _SECTION_41_2], "41", mark=True)
    body = _zip({_SECTION_41_1: b"<html>41:1</html>", _SECTION_41_2: b"%PDF-1.4 41:2"}, [sections])

    [files] = zip_parts.entry_files(body, _manifest([sections]))

    assert [(page.url, page.content_type, page.body) for page in files.pages] == [
        (sections["source_url"], "text/html", b"<html>41:1</html>"),
        (sections["source_url"], "application/pdf", b"%PDF-1.4 41:2"),
    ]


def test_a_part_keeps_its_one_file_or_a_zip_of_its_several_in_order():
    several = _entry([_SECTION_41_1, _SECTION_41_2], "41", mark=True)
    entries = [_ENTRIES[0], several]
    body = _zip({_CHAPTER_31: b"<html>31</html>", _SECTION_41_1: b"<html>41:1</html>", _SECTION_41_2: b"%PDF 41:2"}, entries)
    one_file, two_files = zip_parts.entry_files(body, _manifest(entries))

    assert zip_parts.entry_file(one_file).body == b"<html>31</html>"
    kept = zip_parts.entry_file(two_files)
    assert kept.content_type == "application/zip"
    with zipfile.ZipFile(io.BytesIO(kept.body)) as archive:
        assert archive.namelist() == [_SECTION_41_1, _SECTION_41_2]


def test_a_part_is_named_for_its_chapter_and_carries_its_mark():
    [entry] = _manifest([_ENTRIES[1]]).entries

    assert zip_parts.part_link(entry) == LawPartLink(url=f"{_HOST}/{_CHAPTER_24}", name="24: Chapter 24", form_of_government=True)


def test_the_law_check_reads_the_first_marked_part_or_else_the_first():
    page = FetchedPage(url=_HOST, content_type="text/html", body=b"", by_browser=False)
    unmarked, marked = [ZippedPart(entry=entry, read=ReadPage(page=page, markdown="")) for entry in _manifest(_ENTRIES).entries]

    assert zip_parts.checked_part([unmarked, marked]) == marked
    assert zip_parts.checked_part([unmarked]) == unmarked


@pytest.mark.asyncio
async def test_a_statutes_zip_stores_a_part_per_entry_in_order_with_its_mark_and_its_own_file():
    body = _zip({_CHAPTER_31: _page("31:1"), _CHAPTER_24: _page("24:1")}, _ENTRIES)

    context, api = await _run(
        [_uploaded(_STATUTES)], {}, choice="statute", uploaded={f"document:{_STATUTES.id}": DocumentFile(body=body, content_type="application/zip")}
    )

    assert context.current_state == PipelineRunStatus.SUCCESS
    assert _listed(api) == [
        [
            LawPartLink(url=f"{_HOST}/{_CHAPTER_31}", name="31: Chapter 31", form_of_government=False),
            LawPartLink(url=f"{_HOST}/{_CHAPTER_24}", name="24: Chapter 24", form_of_government=True),
        ]
    ]
    stored = [call.args[1:6] for call in api.store_law_version.await_args_list]
    assert [(law_id, source_url, file) for law_id, source_url, _text, file, _type in stored] == [
        (f"part:{_HOST}/{_CHAPTER_31}", f"{_HOST}/{_CHAPTER_31}", _page("31:1")),
        (f"part:{_HOST}/{_CHAPTER_24}", f"{_HOST}/{_CHAPTER_24}", _page("24:1")),
    ]
    assert "RSA 24:1" in stored[1][2]
    assert context.data.law_version_ids == ["version-1", "version-2"]


@pytest.mark.asyncio
async def test_an_entry_that_will_not_read_stores_nothing_and_files_the_laws_issue():
    body = _zip({_CHAPTER_31: _page("31:1"), _CHAPTER_24: b"<html></html>"}, _ENTRIES)

    context, api = await _run(
        [_uploaded(_STATUTES)], {}, choice="statute", uploaded={f"document:{_STATUTES.id}": DocumentFile(body=body, content_type="application/zip")}
    )

    assert context.data.tried == [TriedUrl(url=_STATUTES.url, reason=TriedReason.FAILED)]
    api.save_parts.assert_not_awaited()
    api.store_law_version.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_zip_whose_manifest_no_longer_fits_is_tried_as_the_law_and_nothing_is_stored():
    body = _zip({_CHAPTER_31: _page("31:1")}, _ENTRIES)

    context, api = await _run(
        [_uploaded(_STATUTES)], {}, choice="statute", uploaded={f"document:{_STATUTES.id}": DocumentFile(body=body, content_type="application/zip")}
    )

    assert context.data.tried == [TriedUrl(url=_STATUTES.url, reason=TriedReason.FAILED)]
    api.store_law_version.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_zip_that_is_not_the_statute_is_tried_and_nothing_is_stored():
    body = _zip({_CHAPTER_31: _page("31:1"), _CHAPTER_24: _page("24:1")}, _ENTRIES)

    context, api = await _run(
        [_uploaded(_STATUTES)], {}, choice="news", uploaded={f"document:{_STATUTES.id}": DocumentFile(body=body, content_type="application/zip")}
    )

    assert context.data.tried == [TriedUrl(url=_STATUTES.url, reason=TriedReason.NOT_THE_TARGET)]
    api.store_law_version.assert_not_awaited()
