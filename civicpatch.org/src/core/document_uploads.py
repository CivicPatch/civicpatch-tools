"""Contract: whether a document may be added, decided from facts the service looked up: one rule set for law kinds, the
statute's zip on top, and none for a general document."""

from pydantic import BaseModel, ConfigDict

from schemas.documents import DocumentDescription, DocumentKind
from shared.schemas import LawKind, SavedLaw
from shared.utils import law_zip


class UnknownLaw(Exception):
    pass


class PartOfALaw(Exception):
    """Contract: a law's text is the whole law, and a run reads no copy of a part's url: send the whole law's text instead."""


class EmptyFile(Exception):
    pass


class UploadFacts(BaseModel):
    """Contract: what the service reads before deciding; `law` is None when the description names no law."""

    model_config = ConfigDict(frozen=True)

    law: SavedLaw | None
    part_at_copy_url: SavedLaw | None


def check_description(jurisdiction_ocdid: str, description: DocumentDescription, facts: UploadFacts) -> None:
    """Contract: a law a document is the text of is a whole law of its place; a copy is never of a part's url."""
    part = facts.part_at_copy_url
    if part is not None:
        raise PartOfALaw(
            f"{description.copy_of_url} is a part of law {part.part_of_law_id}: send that law's whole text with its law_id instead"
        )
    if description.law_id is None:
        return
    law = facts.law
    if law is None:
        raise UnknownLaw(f"No law {description.law_id} on {jurisdiction_ocdid}")
    if law.part_of_law_id is not None:
        raise PartOfALaw(f"Law {law.id} is a part of law {law.part_of_law_id}: add the whole law's text there")


def check_body(kind: DocumentKind, body: bytes) -> None:
    """Contract: raises law_zip.ZipRefused too; a zip of pages is only ever a statute, a general document any file."""
    if not body:
        raise EmptyFile()
    if not law_zip.is_law_zip(body):
        return
    if kind == DocumentKind.STATUTE:
        manifest = law_zip.read_manifest(body)
        problems = law_zip.quote_problems(manifest.entries)
        if problems:
            raise law_zip.ZipRefused("; ".join(problems))
        return
    if not is_law_kind(kind):
        return
    if not law_zip.opens_as_zip(body):
        raise law_zip.ZipRefused("The file starts as a zip but doesn't open: send it again, or as a PDF")
    raise law_zip.ZipRefused(f"Only a statute is a zip of pages: send the {kind.value}'s text as one file")


def is_law_kind(kind: DocumentKind) -> bool:
    for law_kind in LawKind:
        if law_kind.value == kind.value:
            return True
    return False
