import re
from typing import Any, List, Optional

from shared.schemas import LawVersion, SavedLaw
from shared.utils.run_reports import GoverningLawReport, RunOutcome, TriedUrl
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus

CONTENT_TYPE = "text/markdown"

# A tag with a name, closing or not: what a page stripped to its text never contains.
_HTML_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(\s[^<>]*)?>")


def carries_html(text: str) -> bool:
    return _HTML_TAG.search(text) is not None


def successful_run_report(kind: PipelineRunKind, context: dict[str, Any]) -> Optional[GoverningLawReport]:
    if kind != PipelineRunKind.GOVERNING_LAW_COLLECTOR:
        return None
    if RunOutcome.model_validate(context).current_state != PipelineRunStatus.SUCCESS:
        return None
    return GoverningLawReport.model_validate(context["data"])


def versions_to_record(
    laws: List[SavedLaw], read: List[LawVersion], previous: List[LawVersion], tried: List[TriedUrl]
) -> List[str]:
    """Invariant: a law and its parts record one run's versions together, so pipeline 2 never reads half a law."""
    tried_urls = [tried_url.url for tried_url in tried]
    recorded: List[str] = []
    for law in laws:
        if law.part_of_law_id is not None:
            continue
        law_and_parts = [saved_law for saved_law in laws if saved_law.id == law.id or saved_law.part_of_law_id == law.id]
        law_and_part_ids = [saved_law.id for saved_law in law_and_parts]
        unread = False
        for saved_law in law_and_parts:
            if saved_law.url in tried_urls:
                unread = True
        source = previous if unread else read
        for version in source:
            if version.law_id in law_and_part_ids:
                recorded.append(version.id)
    return recorded
