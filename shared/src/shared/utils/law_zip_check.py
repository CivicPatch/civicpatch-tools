import json

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_core import ErrorDetails

from shared.utils.law_zip import ENTRIES_FIELD, LawZipEntry, LawZipManifest, listing_problems, quote_problems

NONE_MARKED = (
    "No chapter has form_of_government true: mark each chapter that sets the offices of counties, cities or towns, "
    "their councils and boards, or how each is chosen"
)
MODEL_RULE_ERROR = "value_error"
TOO_FEW_ERROR = "too_short"


class TitleCount(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    chapters: int


class MarkedChapter(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    chapter: str
    quote: str


class ManifestOk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chapters: int
    marked: int
    titles: tuple[TitleCount, ...]
    marked_chapters: tuple[MarkedChapter, ...]


class ManifestProblems(BaseModel):
    model_config = ConfigDict(frozen=True)

    problems: tuple[str, ...]


def check_manifest(sent: str) -> ManifestOk | ManifestProblems:
    try:
        manifest = LawZipManifest.model_validate_json(sent)
    except ValidationError as error:
        return ManifestProblems(problems=tuple(_refused(error, sent)))
    problems = law_problems(manifest.entries)
    if problems:
        return ManifestProblems(problems=tuple(problems))
    return summary(manifest.entries)


def _refused(error: ValidationError, sent: str) -> list[str]:
    problems: list[str] = []
    for detail in _without_echoes(error.errors()):
        if not _is_listing_rule(detail):
            problems.append(_described(detail))
    sent_entries = _sent_entries(sent)
    fitting = _fitting(sent_entries)
    if fitting:
        problems.extend(listing_problems(fitting))
    problems.extend(quote_problems(fitting))
    problems.extend(chapter_problems(fitting))
    if fitting and len(fitting) == len(sent_entries):
        problems.extend(none_marked_problems(fitting))
    return problems


def _is_listing_rule(detail: ErrorDetails) -> bool:
    return detail["loc"] == () and detail["type"] == MODEL_RULE_ERROR


def _sent_entries(sent: str) -> list[object]:
    try:
        parsed = json.loads(sent)
    except (ValueError, RecursionError):
        return []
    if not isinstance(parsed, dict):
        return []
    entries = parsed.get(ENTRIES_FIELD)
    if not isinstance(entries, list):
        return []
    return entries


def _fitting(sent_entries: list[object]) -> tuple[LawZipEntry, ...]:
    fitting: list[LawZipEntry] = []
    for sent_entry in sent_entries:
        try:
            fitting.append(LawZipEntry.model_validate(sent_entry))
        except ValidationError:
            continue
    return tuple(fitting)


def _without_echoes(details: list[ErrorDetails]) -> list[ErrorDetails]:
    kept: list[ErrorDetails] = []
    for detail in details:
        if detail["type"] != TOO_FEW_ERROR or not _has_errors_inside(detail, details):
            kept.append(detail)
    return kept


def _has_errors_inside(outer: ErrorDetails, details: list[ErrorDetails]) -> bool:
    depth = len(outer["loc"])
    for detail in details:
        if len(detail["loc"]) > depth and detail["loc"][:depth] == outer["loc"]:
            return True
    return False


def _described(detail: ErrorDetails) -> str:
    if not detail["loc"]:
        return detail["msg"]
    where = ".".join(str(part) for part in detail["loc"])
    return f"{where}: {detail['msg']}"


def law_problems(entries: tuple[LawZipEntry, ...]) -> list[str]:
    return quote_problems(entries) + chapter_problems(entries) + none_marked_problems(entries)


def none_marked_problems(entries: tuple[LawZipEntry, ...]) -> list[str]:
    if marked_count(entries) == 0:
        return [NONE_MARKED]
    return []


def chapter_problems(entries: tuple[LawZipEntry, ...]) -> list[str]:
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    for entry in entries:
        chapter = (entry.title, entry.chapter)
        if chapter in seen:
            problems.append(f"{entry.title}, chapter {entry.chapter} is listed twice")
        seen.add(chapter)
    return problems


def marked_count(entries: tuple[LawZipEntry, ...]) -> int:
    marked = 0
    for entry in entries:
        if entry.form_of_government:
            marked += 1
    return marked


def summary(entries: tuple[LawZipEntry, ...]) -> ManifestOk:
    titles: list[str] = []
    counts: list[int] = []
    for entry in entries:
        if entry.title not in titles:
            titles.append(entry.title)
            counts.append(0)
        counts[titles.index(entry.title)] += 1
    by_title = tuple(TitleCount(title=title, chapters=count) for title, count in zip(titles, counts))
    return ManifestOk(
        chapters=len(entries), marked=marked_count(entries), titles=by_title, marked_chapters=marked_chapters(entries)
    )


def marked_chapters(entries: tuple[LawZipEntry, ...]) -> tuple[MarkedChapter, ...]:
    marked: list[MarkedChapter] = []
    for entry in entries:
        if entry.form_of_government_quote is not None:
            marked.append(MarkedChapter(title=entry.title, chapter=entry.chapter, quote=entry.form_of_government_quote))
    return tuple(marked)
