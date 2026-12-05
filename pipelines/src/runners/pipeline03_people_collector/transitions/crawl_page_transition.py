from decimal import Decimal
from typing import List

from runners.pipeline03_people_collector.constants import (
    CRAWL_TIME_BUDGET_S,
    DATA_REQUIREMENT_TOLERANCE,
)
from shared.schemas import PipelineRunLimits
from shared.utils import url_utils
from shared.utils.run_reports import CostCapDetail, PeopleRunReport, Shortfall
from shared.utils.issue_types import IssueType

from ..schemas import (
    Link,
    LinkFrontier,
    LinkStatus,
    PeopleCollectorState,
    PeopleCollectorStep,
    ProgressState,
)
from ..steps.step_02_crawl_page.step_02c_process_page_content.organization_progress import (
    is_done,
)
from ..utils.links import get_links_with_status

# Why the crawl stopped, when it stopped early. `None` is "it did not" and the fourth case —
# having found what it came for — is a *good* stop and needs no reason.
#
# A reason rather than a message, because one of these now has to reach the reviewer as an
# issue and not only the run log; comparing log strings to decide that would be worse.
STOP_COST_CAP = IssueType.COST_CAP_REACHED
STOP_MAX_PAGES = "max_pages_reached"
STOP_TIME_BUDGET = "time_budget_reached"

STOP_MESSAGES = {
    STOP_COST_CAP: "Cost limit reached before data requirements were met",
    STOP_MAX_PAGES: "Max pages reached before data requirements were met",
    STOP_TIME_BUDGET: "Time budget spent before data requirements were met",
}


def next_crawl_state(
    processed_count: int,
    current_cost: Decimal,
    limits: PipelineRunLimits,
    progress: ProgressState,
    elapsed_seconds: float,
) -> tuple[PeopleCollectorState, str | None]:
    if should_stop_for_data_requirement(progress):
        return PeopleCollectorStep.CLEANUP, None

    if should_stop_for_cap(current_cost, limits):
        return PeopleCollectorStep.CLEANUP, STOP_COST_CAP

    if should_stop_for_time_budget(elapsed_seconds):
        return PeopleCollectorStep.CLEANUP, STOP_TIME_BUDGET

    if should_stop_for_max_pages(processed_count, limits, progress):
        return PeopleCollectorStep.CLEANUP, STOP_MAX_PAGES

    return PeopleCollectorStep.CRAWL_PAGE, None


def should_stop_for_cap(current_cost: Decimal, limits: PipelineRunLimits) -> bool:
    return current_cost >= limits.pipeline_run_cap_usd


def should_stop_for_time_budget(
    elapsed_seconds: float, budget_seconds: float = CRAWL_TIME_BUDGET_S
) -> bool:
    return elapsed_seconds >= budget_seconds


def should_stop_for_data_requirement(progress: ProgressState) -> bool:
    """With several organizations, each must be done on its own count — a flat total cannot tell
    "Council complete, Mayor missing" from done, which is how that Seattle run spent its page cap.
    Either way every required role must have been seen: Falls City's council outnumbered its posts
    and the crawl stopped with the mayor's page next in the queue."""
    if progress.organizations:
        return progress.has_target_roles and all(is_done(organization) for organization in progress.organizations)
    found_enough = (
        progress.current_data >= progress.required_data - DATA_REQUIREMENT_TOLERANCE
    )
    return found_enough and progress.has_target_roles and progress.has_target_divisions


def is_short_of_expected(progress: ProgressState) -> bool:
    """Short by more than the tolerance above — the same slack `should_stop_for_data_requirement`
    allows for a single organization. With several, each one's own rule can be met while this total
    is still short, and the reviewer is told."""
    return progress.current_data < progress.required_data - DATA_REQUIREMENT_TOLERANCE


def run_report(stop_reason: str | None, progress: ProgressState) -> PeopleRunReport:
    shortfall = Shortfall(found=progress.current_data, expected=progress.required_data) if is_short_of_expected(progress) else None
    return PeopleRunReport(stopped_at_cost_cap=stop_reason == STOP_COST_CAP, shortfall=shortfall)


def cost_cap_detail(current_cost: Decimal, limits: PipelineRunLimits, frontier: LinkFrontier) -> CostCapDetail:
    """The spend against the cap, and the pages left unread when it was reached."""
    unread = [link.url for link in get_links_with_status(frontier, [LinkStatus.PENDING])]
    return CostCapDetail(spent_usd=current_cost, cap_usd=limits.pipeline_run_cap_usd, unfinished=unread)


def should_stop_for_max_pages(
    processed_count: int, limits: PipelineRunLimits, progress: ProgressState
) -> bool:
    return processed_count >= max_pages_allowed(limits, progress)


def max_pages_allowed(limits: PipelineRunLimits, progress: ProgressState) -> int:
    return limits.max_pages + progress.required_data


def describe_progress(
    processed_count: int,
    current_cost: Decimal,
    limits: PipelineRunLimits,
    progress: ProgressState,
    elapsed_seconds: float,
) -> str:
    """One line per processed page, for the run log. Every stop condition is in it, so a run
    that keeps going says which requirement is still unmet — the question that took a container
    shell to answer before."""
    return (
        f"Progress: {progress.current_data}/{progress.required_data} people "
        f"(tolerance {DATA_REQUIREMENT_TOLERANCE}) · "
        f"roles={'y' if progress.has_target_roles else 'n'} "
        f"divisions={'y' if progress.has_target_divisions else 'n'} · "
        f"pages {processed_count}/{max_pages_allowed(limits, progress)} · "
        f"cost ${current_cost:.4f}/${limits.pipeline_run_cap_usd} · "
        f"time {elapsed_seconds / 60:.0f}/{CRAWL_TIME_BUDGET_S / 60:.0f} min"
    )
