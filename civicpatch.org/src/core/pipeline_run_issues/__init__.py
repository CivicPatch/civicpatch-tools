"""The issue a collector run files, from the report it sends at its end: the shared models each
pipeline's context extends (`shared.utils.run_reports`), read once from the uploaded context. A
failure first, whatever the kind; else the kind's own reader, one module each."""

from typing import Any, Callable, Optional

from shared.schemas import LawKind
from shared.utils.run_reports import RunOutcome
from shared.utils.statuses import PipelineRunKind
from . import governing_law, organizations, people
from .failures import failure_issue
from .issue import Issue


ISSUE_READERS: dict[PipelineRunKind, Callable[[dict[str, Any]], Optional[Issue]]] = {
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: organizations.read,
    PipelineRunKind.PEOPLE_COLLECTOR: people.read,
}


def run_issue(kind: PipelineRunKind, context: dict[str, Any], required_kinds: list[LawKind]) -> Optional[Issue]:
    failed = failure_issue(RunOutcome.model_validate(context))
    if failed is not None:
        return failed
    if kind == PipelineRunKind.GOVERNING_LAW_COLLECTOR:
        return governing_law.read(context["data"], required_kinds)
    return ISSUE_READERS[kind](context["data"])
