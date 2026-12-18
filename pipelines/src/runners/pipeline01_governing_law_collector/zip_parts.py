"""Contract: a law's zip (shared.utils.law_zip) as pipeline 1 reads it: one part per manifest entry, its files read
in memory by their manifest names, never written to disk."""

import io
import zipfile
from typing import List

from pydantic import BaseModel, ConfigDict
from shared.schemas import LawPartLink
from shared.utils.law_zip import LawZipEntry, LawZipManifest, ZipRefused, read_manifest
from shared.utils.run_reports import TriedReason, UnverifiedMark
from utils.log_utils import PipelineRunLogger

from converters.page import FetchedPage

from . import read
from .schemas import ReadPage, ZippedPart

PDF_SUFFIX = ".pdf"
PDF_TYPE = "application/pdf"
HTML_TYPE = "text/html"
ZIP_TYPE = "application/zip"
PAGE_BREAK = "\n\n"


class EntryFiles(BaseModel):
    model_config = ConfigDict(frozen=True)

    entry: LawZipEntry
    pages: List[FetchedPage]


def content_type_of(path: str) -> str:
    if path.lower().endswith(PDF_SUFFIX):
        return PDF_TYPE
    return HTML_TYPE


def entry_files(body: bytes, manifest: LawZipManifest) -> List[EntryFiles]:
    found: List[EntryFiles] = []
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        for entry in manifest.entries:
            pages = [
                FetchedPage(url=entry.source_url, content_type=content_type_of(path), body=archive.read(path), by_browser=False)
                for path in entry.paths
            ]
            found.append(EntryFiles(entry=entry, pages=pages))
    return found


def entry_file(files: EntryFiles) -> FetchedPage:
    """Contract: the one file a part's version keeps: the page itself, or a zip of its pages in order."""
    if len(files.pages) == 1:
        return files.pages[0]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, page in zip(files.entry.paths, files.pages):
            archive.writestr(path, page.body)
    return FetchedPage(url=files.entry.source_url, content_type=ZIP_TYPE, body=buffer.getvalue(), by_browser=False)


def part_link(part: ZippedPart) -> LawPartLink:
    entry = part.entry
    marked = entry.form_of_government and unverified_mark(part) is None
    return LawPartLink(url=entry.source_url, name=f"{entry.chapter}: {entry.heading}", form_of_government=marked)


def unverified_marks(parts: List[ZippedPart]) -> List[UnverifiedMark]:
    found: List[UnverifiedMark] = []
    for part in parts:
        mark = unverified_mark(part)
        if mark is not None:
            found.append(mark)
    return found


def unverified_mark(part: ZippedPart) -> UnverifiedMark | None:
    entry = part.entry
    quote = entry.form_of_government_quote
    if not entry.form_of_government or quote is None:
        return None
    if quote_found(quote, part.read.markdown):
        return None
    return UnverifiedMark(title=entry.title, chapter=entry.chapter, source_url=entry.source_url, quote=quote)


def quote_found(quote: str, markdown: str) -> bool:
    return _collapsed(quote) in _collapsed(markdown)


def _collapsed(text: str) -> str:
    return " ".join(text.split())


def checked_part(parts: List[ZippedPart]) -> ZippedPart:
    for part in parts:
        if part.entry.form_of_government:
            return part
    return parts[0]


async def read_zip(file: FetchedPage, logger: PipelineRunLogger) -> List[ZippedPart]:
    """Invariant: a law is stored whole or not at all, so the first entry that won't read raises Unread."""
    try:
        manifest = read_manifest(file.body)
    except ZipRefused as refused:
        logger.warning(f"{file.url}: the uploaded zip is refused, {refused}")
        raise read.Unread(file.url, TriedReason.FAILED) from refused
    parts: List[ZippedPart] = []
    for files in entry_files(file.body, manifest):
        markdowns: List[str] = []
        for page in files.pages:
            markdowns.append((await read.read_file(page, logger)).markdown)
        parts.append(ZippedPart(entry=files.entry, read=ReadPage(page=entry_file(files), markdown=PAGE_BREAK.join(markdowns))))
    logger.info(f"{file.url}: {len(parts)} part(s) read from the uploaded zip")
    return parts
