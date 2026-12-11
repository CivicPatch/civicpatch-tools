"""Which laws a pipeline 1 run reads from a person's upload in place of the web."""

from shared.schemas import CollectedLaw, LawUpload, SavedLaw


def with_uploads(laws: list[SavedLaw], uploads: list[LawUpload]) -> list[CollectedLaw]:
    """`uploads`: at most one per law, the one for its current url."""
    by_law: dict[str, LawUpload] = {}
    for upload in uploads:
        by_law[upload.law_id] = upload
    return [CollectedLaw(**law.model_dump(), upload=by_law.get(law.id)) for law in laws]
