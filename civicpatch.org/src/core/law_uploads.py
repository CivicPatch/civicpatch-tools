"""Which laws a pipeline 1 run reads from a person's upload in place of the web."""

from pydantic import BaseModel, ConfigDict

from shared.schemas import CollectedLaw, LawUpload, SavedLaw
from shared.utils.run_reports import BLOCKED_REASONS, MissDetail, Missing, TriedUrl


def with_uploads(laws: list[SavedLaw], uploads: list[LawUpload]) -> list[CollectedLaw]:
    """`uploads`: at most one per law, the one for its current url."""
    by_law: dict[str, LawUpload] = {}
    for upload in uploads:
        by_law[upload.law_id] = upload
    return [CollectedLaw(**law.model_dump(), upload=by_law.get(law.id)) for law in laws]


class BlockedPlace(BaseModel):
    """A place pipeline 1 was kept out of: the urls that refused it, and the laws a file can be sent for."""

    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    jurisdiction_name: str
    missing: Missing
    blocked: list[TriedUrl]
    laws: list[SavedLaw]


def blocked_place(jurisdiction_ocdid: str, jurisdiction_name: str, detail: MissDetail, laws: list[SavedLaw]) -> BlockedPlace:
    blocked = [tried for tried in detail.tried if tried.reason in BLOCKED_REASONS]
    own_laws = [law for law in laws if law.jurisdiction_ocdid == jurisdiction_ocdid]
    return BlockedPlace(
        jurisdiction_ocdid=jurisdiction_ocdid,
        jurisdiction_name=jurisdiction_name,
        missing=detail.missing,
        blocked=blocked,
        laws=own_laws,
    )
