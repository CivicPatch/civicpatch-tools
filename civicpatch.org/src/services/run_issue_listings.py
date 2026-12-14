"""The run issue listing and its counts, narrowed to the cells an outcome filter picks. Orchestration only."""

from database.issue_listings import get_pipeline_run_issue_counts, get_pipeline_run_issues_page
from database.pipeline_outcomes import get_matching_cells
from schemas.issues import RunIssueRow
from schemas.jurisdiction_pipelines import OutcomeFilter
from shared.utils.statuses import PipelineRunKind


async def get_run_issues_page(
    issue_types: list[str],
    page: int,
    per_page: int,
    *,
    sort_desc: bool,
    state_code: str | None,
    show_archived: bool,
    pipeline_kind: PipelineRunKind | None,
    cell_filter: OutcomeFilter | None,
    jurisdiction_ocdid: str | None,
) -> tuple[list[RunIssueRow], int]:
    cells = await get_matching_cells(cell_filter) if cell_filter else None
    return await get_pipeline_run_issues_page(
        issue_types,
        page,
        per_page,
        sort_desc,
        state_code=state_code,
        show_archived=show_archived,
        pipeline_kind=pipeline_kind,
        cells=cells,
        jurisdiction_ocdid=jurisdiction_ocdid,
    )


async def get_run_issue_counts(
    *,
    state_code: str | None,
    pipeline_kind: PipelineRunKind | None,
    cell_filter: OutcomeFilter | None,
    jurisdiction_ocdid: str | None,
) -> dict[str, int]:
    cells = await get_matching_cells(cell_filter) if cell_filter else None
    return await get_pipeline_run_issue_counts(
        state_code=state_code, pipeline_kind=pipeline_kind, cells=cells, jurisdiction_ocdid=jurisdiction_ocdid
    )
