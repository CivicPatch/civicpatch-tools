"""Contract: a law's text sent as a zip of its chapters' pages, with `manifest.json` at the top saying what each
file is. cp.org refuses a zip that breaks these rules before it is stored; pipeline 1 reads the same manifest."""

import io
import zipfile

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from shared.utils.file_limits import MAX_FILE_BYTES, MAX_PARTS
from shared.utils.url_utils import refuse_non_web_url, same_domain

MANIFEST_NAME = "manifest.json"
ZIP_MAGIC = b"PK\x03\x04"
DOCX_DOCUMENT = "word/document.xml"
LAW_FILE_SUFFIXES = (".html", ".htm", ".pdf")
# Constraint: zipfile inflates bzip2 and LZMA whole, past any declared size; stored and deflate it reads in chunks.
ZIP_COMPRESSIONS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
PARENT_DIRECTORY = ".."
ENTRIES_FIELD = "entries"
UNQUOTED_MARK = (
    "form_of_government is true without form_of_government_quote: quote, word for word, the sentence that sets an "
    "office or how it is chosen"
)
QUOTE_ON_FALSE = "form_of_government_quote is set on a chapter marked false: mark it true or drop the quote"


class ZipRefused(Exception):
    pass


def path_refusal(path: str) -> str | None:
    if path.startswith("/"):
        return f"{path} is an absolute path"
    if "\\" in path:
        return f"{path} has a backslash: use / between folders"
    if PARENT_DIRECTORY in path.split("/"):
        return f"{path} climbs out of the zip with .."
    if not path.lower().endswith(LAW_FILE_SUFFIXES):
        return f"{path} is not an HTML or PDF file"
    return None


class LawZipEntry(BaseModel):
    """Contract: one chapter, its files in order, joined into one part of the law."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    paths: tuple[str, ...] = Field(min_length=1)
    source_url: str
    title: str = Field(min_length=1)
    chapter: str = Field(min_length=1)
    heading: str = Field(min_length=1)
    form_of_government: bool
    form_of_government_quote: str | None = Field(default=None, min_length=1)

    @field_validator("source_url")
    @classmethod
    def validate_link(cls, url: str) -> str:
        refuse_non_web_url(url)
        return url

    @field_validator("paths")
    @classmethod
    def validate_paths(cls, paths: tuple[str, ...]) -> tuple[str, ...]:
        for path in paths:
            refusal = path_refusal(path)
            if refusal is not None:
                raise ValueError(refusal)
        return paths


class LawZipManifest(BaseModel):
    """Contract: the chapters in the code's own order, which becomes their parts' order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entries: tuple[LawZipEntry, ...] = Field(min_length=1, max_length=MAX_PARTS)

    @model_validator(mode="after")
    def _each_file_and_url_once_on_one_host(self) -> "LawZipManifest":
        problems = listing_problems(self.entries)
        if problems:
            raise ValueError("; ".join(problems))
        return self


def listing_problems(entries: tuple[LawZipEntry, ...]) -> list[str]:
    first_url = entries[0].source_url
    problems: list[str] = []
    seen_paths: set[str] = set()
    seen_urls: set[str] = set()
    for entry in entries:
        if not same_domain(first_url, entry.source_url):
            problems.append(f"{entry.source_url} is on another host than {first_url}: one source a zip")
        if entry.source_url in seen_urls:
            problems.append(f"{entry.source_url} is listed twice")
        seen_urls.add(entry.source_url)
        for path in entry.paths:
            if path in seen_paths:
                problems.append(f"{path} is listed twice")
            seen_paths.add(path)
    return problems


def quote_problems(entries: tuple[LawZipEntry, ...]) -> list[str]:
    problems: list[str] = []
    for entry in entries:
        if entry.form_of_government and entry.form_of_government_quote is None:
            problems.append(f"{entry.title}, chapter {entry.chapter}: {UNQUOTED_MARK}")
        if not entry.form_of_government and entry.form_of_government_quote is not None:
            problems.append(f"{entry.title}, chapter {entry.chapter}: {QUOTE_ON_FALSE}")
    return problems


def manifest_paths(manifest: LawZipManifest) -> list[str]:
    paths: list[str] = []
    for entry in manifest.entries:
        paths.extend(entry.paths)
    return paths


def opens_as_zip(body: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(body)):
            return True
    except zipfile.BadZipFile:
        return False


def is_law_zip(body: bytes) -> bool:
    """Contract: a zip that isn't a Word file; one that doesn't open counts, so read_manifest says why."""
    if not body.startswith(ZIP_MAGIC):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            return DOCX_DOCUMENT not in archive.namelist()
    except zipfile.BadZipFile:
        return True


def read_manifest(body: bytes) -> LawZipManifest:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            members = [info for info in archive.infolist() if not info.is_dir()]
            refuse_unsafe_members(members)
            manifest = parsed_manifest(archive)
    except zipfile.BadZipFile as error:
        raise ZipRefused(f"The zip doesn't open: {error}") from error
    refuse_unlisted(manifest, [member.filename for member in members if member.filename != MANIFEST_NAME])
    return manifest


def refuse_unsafe_members(members: list[zipfile.ZipInfo]) -> None:
    unpacked = 0
    seen: list[str] = []
    for member in members:
        if member.filename in seen:
            raise ZipRefused(f"{member.filename} is in the zip twice")
        seen.append(member.filename)
        if member.compress_type not in ZIP_COMPRESSIONS:
            raise ZipRefused(f"{member.filename} is compressed other than stored or deflate")
        refusal = None if member.filename == MANIFEST_NAME else path_refusal(member.filename)
        if refusal is not None:
            raise ZipRefused(refusal)
        unpacked += member.file_size
    if unpacked > MAX_FILE_BYTES:
        raise ZipRefused(f"The zip unpacks to {unpacked} bytes, past the cap of {MAX_FILE_BYTES}")


def parsed_manifest(archive: zipfile.ZipFile) -> LawZipManifest:
    try:
        sent = archive.read(MANIFEST_NAME)
    except KeyError as error:
        raise ZipRefused(f"No {MANIFEST_NAME} at the zip's top level") from error
    try:
        return LawZipManifest.model_validate_json(sent)
    except ValidationError as error:
        raise ZipRefused(f"{MANIFEST_NAME} doesn't fit its schema: {error}") from error


def refuse_unlisted(manifest: LawZipManifest, zipped: list[str]) -> None:
    listed = manifest_paths(manifest)
    missing = [path for path in listed if path not in zipped]
    if missing:
        raise ZipRefused(f"{MANIFEST_NAME} lists files the zip lacks: {', '.join(sorted(missing))}")
    left_out = [path for path in zipped if path not in listed]
    if left_out:
        raise ZipRefused(f"{MANIFEST_NAME} leaves out files in the zip: {', '.join(sorted(left_out))}")
