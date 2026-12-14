"""Which document a pipeline 1 run reads in place of a law's url, and what a blocked download lists."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from schemas.documents import DocumentDescription
from shared.schemas import CollectedLaw, LawDocument, LawKind, SavedLaw
from shared.utils.run_reports import BLOCKED_REASONS, MissDetail, Missing, TriedUrl
from shared.utils.statuses import PipelineRunKind


class LawDocuments(BaseModel):
    """A law's own text, if linked while its url stood, and the newest copy of its url from any place."""

    model_config = ConfigDict(frozen=True)

    law_id: str
    text: LawDocument | None
    url_copy: LawDocument | None


def with_documents(laws: list[SavedLaw], found: list[LawDocuments]) -> list[CollectedLaw]:
    by_law: dict[str, LawDocuments] = {}
    for law_documents in found:
        by_law[law_documents.law_id] = law_documents
    collected = []
    for law in laws:
        law_documents = by_law.get(law.id)
        text = law_documents.text if law_documents else None
        url_copy = law_documents.url_copy if law_documents else None
        collected.append(CollectedLaw(**law.model_dump(), text=text, url_copy=url_copy))
    return collected


def starts_a_law_run(description: DocumentDescription, laws_read: list[SavedLaw]) -> bool:
    """`laws_read`: the laws the place's pipeline 1 run reads, its state's too."""
    if description.law_id is not None:
        return True
    for law in laws_read:
        if law.url == description.copy_of_url:
            return True
    return False


class FailingRuns(BaseModel):
    """A place's runs of one pipeline that filed a miss since its last clean run: the first one's start, and how many."""

    model_config = ConfigDict(frozen=True)

    since: datetime
    runs: int


class BlockedDownload(BaseModel):
    """A place a pipeline was kept out of: the urls that refused it, and the laws a document can be the text of."""

    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    jurisdiction_name: str
    pipeline_kind: PipelineRunKind
    missing: Missing
    missing_kinds: list[LawKind]
    blocked: list[TriedUrl]
    not_read: list[TriedUrl]
    failing: FailingRuns
    laws: list[SavedLaw]


def blocked_download(
    jurisdiction_ocdid: str,
    jurisdiction_name: str,
    pipeline_kind: PipelineRunKind,
    detail: MissDetail,
    failing: FailingRuns,
    laws: list[SavedLaw],
) -> BlockedDownload:
    blocked: list[TriedUrl] = []
    not_read: list[TriedUrl] = []
    for tried in detail.tried:
        if tried.reason in BLOCKED_REASONS:
            blocked.append(tried)
        elif pipeline_kind == PipelineRunKind.GOVERNING_LAW_COLLECTOR:
            not_read.append(tried)
    own_laws = [law for law in laws if law.jurisdiction_ocdid == jurisdiction_ocdid]
    return BlockedDownload(
        jurisdiction_ocdid=jurisdiction_ocdid,
        jurisdiction_name=jurisdiction_name,
        pipeline_kind=pipeline_kind,
        missing=detail.missing,
        missing_kinds=detail.missing_kinds,
        blocked=blocked,
        not_read=not_read,
        failing=failing,
        laws=own_laws,
    )
