import re
from typing import Any, List

from shared.utils.run_reports import GoverningLawReport, RunOutcome
from shared.utils.statuses import PipelineRunKind, PipelineRunStatus

CONTENT_TYPE = "text/markdown"

# A tag with a name, closing or not: what a page stripped to its text never contains.
_HTML_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(\s[^<>]*)?>")


def carries_html(text: str) -> bool:
    return _HTML_TAG.search(text) is not None


def versions_read(kind: PipelineRunKind, context: dict[str, Any]) -> List[str]:
    """What a pipeline 1 run that ended well and read every law and part read; any other run records nothing,
    so pipeline 2 keeps reading the last complete run's."""
    if kind != PipelineRunKind.GOVERNING_LAW_COLLECTOR:
        return []
    if RunOutcome.model_validate(context).current_state != PipelineRunStatus.SUCCESS:
        return []
    report = GoverningLawReport.model_validate(context["data"])
    if report.tried:
        return []
    return report.law_version_ids
