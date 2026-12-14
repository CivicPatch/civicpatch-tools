import logging
import math
import os
import time
from dataclasses import asdict
from typing import Optional

import lib.files as file_utils
import lib.buckets as buckets
import lib.storage as storage_service
import lib.temporal.client as temporal_service
import services.extras_organizations as extras_organizations_service
import services.governing_law as governing_law_service
import database.government_forms as government_forms_db
import services.jurisdiction_scrape_candidate as candidate_service
import services.pipeline_runs as pipeline_run_service
import services.spend_budget as spend_budget_service
import shared.utils.id_utils
from database.issue_listings import (
    get_changeset_issue_counts,
    get_changeset_issues_page,
    get_issue_by_id,
)
from database.issues import resolve_issue, resolve_issues, set_issue_flagged
import database.users
from database.publications import dismiss_changeset
from database.source_pages import published_source_pages
from database.pipeline_runs import (
    get_active_pipeline_runs,
    get_pipeline_run,
    get_pipeline_run_status,
    register_run,
    update_pipeline_run_status,
)
from database.review_pool import (
    has_open_review,
)
from database.changesets import (
    get_issue_changeset_details,
)
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import JSONResponse
from lib.auth import require_route_access
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole, has_at_least
from core.jurisdiction_pipelines import issue_cell_filter
from schemas.issues import IssuesPage, RunIssueRow
from schemas.jurisdiction_pipelines import PipelineOutcome
from services.run_issue_listings import get_run_issue_counts, get_run_issues_page
from schemas.pipeline_runs import (
    BatchPipelineRunRequest,
    CreatePipelineRunRequest,
    CreatePipelineRunResponse,
    DismissPipelineIssuesRequest,
    DismissPipelineIssuesResponse,
    ErrorResponse,
    FlagPipelineIssueRequest,
    GetPipelineRunStatusResponse,
    HandleSubmitPipelineRunArtifactsRequest,
    RegisterPipelineRunRequest,
    ServerDetail,
    UpdatePipelineRunStatusRequest,
    UpdatePipelineRunStatusResponse,
)
from services import people_collector, pipeline_run_submissions
from shared.utils.statuses import (
    ChangesetKind,
    DismissalReason,
    PipelineRunKind,
    PipelineRunStatus,
)

logger = logging.getLogger(__name__)

_is_production = os.getenv("APP_ENVIRONMENT", "").lower() == "production"

# The environment decides, not the caller. A remote dispatch outside production starts a real
# GitHub Actions run that cannot reach this host to register itself, and a local dispatch in
# production has no pipeline to reach — so neither is a choice worth offering.
_DISPATCH_MODE_LOCAL = "local"
DISPATCH_MODE = "remote" if _is_production else _DISPATCH_MODE_LOCAL

# A run's arguments_json key; false reads every page fresh (dev measurements, `scrape-local --no-cache`).
USE_CACHE_ARGUMENT = "use_cache"

# What each collector run is told when it starts, by its kind.
COLLECTOR_CONFIGS = {
    PipelineRunKind.GOVERNING_LAW_COLLECTOR: governing_law_service.collector_config,
    PipelineRunKind.ORGANIZATIONS_COLLECTOR: extras_organizations_service.collector_config,
}


# Which of the two an admin is looking at. Separate queries and separate pages — a pipeline
# issue is for whoever runs the scrapes, a reported one for whoever reviews rosters — but the
# two share a response shape, so they share these routes.
PIPELINE_RUN_ISSUES = "pipeline_run"
CHANGESET_ISSUES = "changeset"

PAUSED_CONTEXT_BUCKET = buckets.ARTIFACTS


def _build_request_row(r: dict) -> dict:
    args = r.get("arguments_json") or {}
    url = args.get("url")
    return {
        "changeset_id": r.get("changeset_id"),
        "pipeline_run_id": r.get("pipeline_run_id"),
        "jurisdiction_ocdid": r.get("jurisdiction_ocdid"),
        "jurisdiction_name": r.get("jurisdiction_name"),
        # The page's URL is its ocdid; the frontend encodes it.
        "jurisdiction_path": r.get("jurisdiction_ocdid"),
        "url": url,
        "source_urls": [url] if url else [],
    }


async def _register_pipeline_run_bg(request: RegisterPipelineRunRequest) -> None:
    try:
        await register_run(
            run_id=request.pipeline_run_id,
            kind=PipelineRunKind.PEOPLE_COLLECTOR,
            if_not_exists=True,
            arguments_json={
                "jurisdiction_ocdid": request.jurisdiction_ocdid,
                "name": request.name,
                "url": request.url,
                "source_urls": None,
            },
            jurisdiction_ocdid=request.jurisdiction_ocdid,
        )
    except Exception:
        logger.exception(
            f"[{request.pipeline_run_id}] Failed to register pipeline run in background"
        )


def get_router(api_key_header):
    router = APIRouter()

    @router.post(
        "",
        summary="Trigger a people collector pipeline run",
        description="Trigger a new people collector pipeline run.",
        response_model=CreatePipelineRunResponse,
        responses={
            409: {
                "model": ErrorResponse,
                "description": "A scrape for this jurisdiction is already running or awaiting review",
            },
            429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
            500: {"model": ErrorResponse, "description": "Internal server error"},
        },
    )
    async def create_people_pipeline_run_endpoint(
        request: CreatePipelineRunRequest,
        user: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        if await has_open_review(request.jurisdiction_ocdid):
            return JSONResponse(
                content=ErrorResponse(
                    error="A scrape for this jurisdiction is already awaiting review"
                ).model_dump(),
                status_code=409,
            )

        try:
            pipeline_run_id = shared.utils.id_utils.make_id()
            await register_run(
                run_id=pipeline_run_id,
                kind=PipelineRunKind.PEOPLE_COLLECTOR,
                arguments_json={
                    "jurisdiction_ocdid": request.jurisdiction_ocdid,
                    "name": request.name,
                    "url": request.url,
                    "source_urls": request.source_urls,
                },
                jurisdiction_ocdid=request.jurisdiction_ocdid,
                created_by_user_id=user.user_id,
            )
            await temporal_service.start_people_collector_workflow(
                jurisdiction_ocdid=request.jurisdiction_ocdid,
                pipeline_run_id=pipeline_run_id,
                dispatch_mode=DISPATCH_MODE,
                url=request.url,
                source_urls=request.source_urls,
            )
        except Exception as e:
            logger.exception(f"Error creating pipeline run: {e}")
            return JSONResponse(
                content=ErrorResponse(
                    error="Failed to start people collector workflow"
                ).model_dump(),
                status_code=500,
            )

        return CreatePipelineRunResponse(
            pipeline_run_id=pipeline_run_id, status=PipelineRunStatus.PENDING
        )

    @router.post(
        "/batch", summary="Start this state's scrape as one durable workflow"
    )
    async def create_batch_pipeline_runs_endpoint(
        request: BatchPipelineRunRequest,
        user: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.ADMINS)
        ),
    ):
        """Starts the workflow and returns; it picks its own candidates.

        This used to select candidates and register a changeset per jurisdiction *before*
        starting Temporal. Two reasons it does not any more:

        - a crash between the writes and the start left orphaned pending changesets that
          nothing would ever complete;
        - a Temporal Schedule can only pass fixed arguments, so a scheduled scrape can hand
          the workflow a state and nothing else. The manual path now ends where a scheduled
          one will.
        """
        workflow_id = await temporal_service.start_collector_state_workflow(
            PipelineRunKind.PEOPLE_COLLECTOR, request.state, request.num_jurisdictions, user.user_id, DISPATCH_MODE
        )
        return {"data": {"workflow_id": workflow_id, "state": request.state}}

    @router.post("/batch/claim", include_in_schema=False)
    async def claim_jurisdictions_for_people_collector_endpoint(
        request: BatchPipelineRunRequest,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        """What the workflow calls to find its work. Synchronous, unlike `/register`: the
        workflow must know the changesets exist before it dispatches anything at them."""
        try:
            items = await candidate_service.claim_jurisdictions_for_people_collector(
                request.state, request.num_jurisdictions, request.created_by_user_id
            )
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
        return {"data": {"jurisdictions": items}}

    @router.get("/budget_cap", include_in_schema=False)
    async def budget_cap_endpoint(
        state: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        """Which monthly cap this state has reached, if any — what the scrape workflow polls
        before dispatching another slice. Over HTTP rather than a shared pool: see
        workers/pipeline_runs.py, this queue's worker never opens its own database connection."""
        cap = await spend_budget_service.cap_reached_for(state, PipelineRunKind.PEOPLE_COLLECTOR)
        return {"data": {"cap": cap.value if cap else None}}

    @router.post("/register", include_in_schema=False)
    async def register_pipeline_run_endpoint(
        request: RegisterPipelineRunRequest,
        background_tasks: BackgroundTasks,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        background_tasks.add_task(_register_pipeline_run_bg, request)
        return {"data": {"pipeline_run_id": request.pipeline_run_id}}


    @router.get("/{pipeline_run_id}/config", include_in_schema=False)
    async def get_pipeline_run_config_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        pipeline_run = await get_pipeline_run(pipeline_run_id)
        if not pipeline_run:
            raise HTTPException(status_code=404, detail="Pipeline run not found")
        args = pipeline_run.get("arguments_json") or {}
        government = await government_forms_db.get_resolved_government(
            pipeline_run["jurisdiction_ocdid"]
        )
        governing_law_organizations = await extras_organizations_service.get_extras_organizations(
            pipeline_run["jurisdiction_ocdid"]
        )
        return {
            "name": args.get("name"),
            "url": args.get("url"),
            "source_urls": args.get("source_urls"),
            # Asked for rather than carried: the run already knows its cap, so nothing
            # between here and the scraper has to pass it along — not the workflow, not the
            # activities, not the Actions workflow in the other repo. Null means inherit.
            "pipeline_run_cap_usd": pipeline_run.get("pipeline_run_cap_usd"),
            # Resolved when asked, like the cap: every trigger gets it without carrying it,
            # and the run sees the saved form and config as of its start.
            "government_form": government.government_form,
            # Live, like the rest: what the run may reuse is whatever is published when it starts.
            "published_source_pages": [
                page.model_dump()
                for page in await published_source_pages(pipeline_run["jurisdiction_ocdid"])
            ] if args.get(USE_CACHE_ARGUMENT, True) else [],
            # The posts its governing law establishes (the organizations collector's); empty
            # until that has run.
            "governing_law_posts": [
                post.model_dump(mode="json") for post in governing_law_organizations.posts
            ] if governing_law_organizations else [],
        }

    @router.get("/{pipeline_run_id}/collector_config", include_in_schema=False)
    async def get_collector_config_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        """The collectors' counterpart of `/config`, answered by the run's own kind: asked for,
        like the scrape's, so nothing between dispatch and the run has to carry it."""
        pipeline_run = await get_pipeline_run(pipeline_run_id)
        if not pipeline_run:
            raise HTTPException(status_code=404, detail="Pipeline run not found")
        collector_config = COLLECTOR_CONFIGS.get(pipeline_run["kind"])
        if collector_config is None:
            raise HTTPException(status_code=404, detail=f"Not a collector run: {pipeline_run['kind']}")
        try:
            config = await collector_config(pipeline_run["jurisdiction_ocdid"])
        except (governing_law_service.UnknownJurisdiction, extras_organizations_service.UnknownJurisdiction):
            raise HTTPException(status_code=404, detail="Jurisdiction not found")
        return {**config.model_dump(mode="json"), "pipeline_run_cap_usd": pipeline_run.get("pipeline_run_cap_usd")}

    @router.get("/{pipeline_run_id}/extras_organizations/{input_hash}", include_in_schema=False)
    async def get_extras_organizations_by_input_hash_endpoint(
        pipeline_run_id: str,
        input_hash: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        """An organizations run's way to copy another jurisdiction's answer read from the same inputs."""
        if not await get_pipeline_run(pipeline_run_id):
            raise HTTPException(status_code=404, detail="Pipeline run not found")
        organizations = await extras_organizations_service.get_extras_organizations_by_input_hash(input_hash)
        if organizations is None:
            raise HTTPException(status_code=404, detail="No answer read from these inputs")
        return {"data": organizations.model_dump(mode="json")}

    # ── Pipeline Runs: Status & Progress ──────────────

    @router.patch(
        "/{pipeline_run_id}/status",
        summary="Update pipeline run status and progress",
        description="Update status and/or progress of a specific pipeline run by its run ID.",
        include_in_schema=False,
    )
    async def patch_pipeline_run_status_endpoint(
        pipeline_run_id: str,
        request: UpdatePipelineRunStatusRequest,
        background_tasks: BackgroundTasks,
        user: Identity = Depends(
            require_route_access(
                RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.ACCEPTED
            )
        ),
    ):
        background_tasks.add_task(
            pipeline_run_service.apply_pipeline_run_status,
            pipeline_run_id,
            request.status,
            request.progress,
            request.jurisdiction_ocdid,
            request.error_type,
            request.error_detail,
        )

        return UpdatePipelineRunStatusResponse(
            pipeline_run_id=pipeline_run_id, status=request.status, progress=request.progress
        )

    # ── Pipeline Runs: Submit & Results ───────────────

    @router.post(
        "/{pipeline_run_id}/submit",
        summary="Upload zip file containing municipal data",
        description="Accepts a zip file containing municipal data and processes it",
        include_in_schema=False,
    )
    async def submit_people_endpoint(
        pipeline_run_id: str,
        file: UploadFile,
        background_tasks: BackgroundTasks,
        jurisdiction_ocdid: str = Form(...),
        pipeline_run_status: Optional[str] = Form(None),
        env: str = Form("production"),
        _user: Identity = Depends(
            require_route_access(
                RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.ACCEPTED
            )
        ),
    ):
        start_time = time.time()

        if not file.filename:
            raise HTTPException(status_code=400, detail="No file name available")

        if not file.filename.lower().endswith(".zip"):
            raise HTTPException(status_code=400, detail="Only .zip files are accepted")
        if file.content_type not in ["application/zip", "application/x-zip-compressed"]:
            raise HTTPException(
                status_code=400, detail="Invalid content type for zip file"
            )

        logger.info(f"Processing intake for {pipeline_run_id} - {jurisdiction_ocdid}")

        file_path, temp_dir = await file_utils.save_upload_to_temp(file)

        pipeline_run = await get_pipeline_run(pipeline_run_id)
        if pipeline_run is None:
            raise HTTPException(status_code=404, detail="Pipeline run not found")
        kind = PipelineRunKind(pipeline_run["kind"])
        if kind != PipelineRunKind.PEOPLE_COLLECTOR:
            background_tasks.add_task(pipeline_run_submissions.handle_pipeline_run_submission, kind, pipeline_run_id, file_path, temp_dir)
            return {"pipeline_run_id": pipeline_run_id, "status": "processing"}

        request_obj = HandleSubmitPipelineRunArtifactsRequest(
            pipeline_run_id=pipeline_run_id,
            jurisdiction_ocdid=jurisdiction_ocdid,
            server_detail=ServerDetail(user_email="jobs-people@civicpatch.org"),
            zip_path=file_path,
            temp_dir=temp_dir,
            pipeline_run_status=pipeline_run_status,
            env=env,
        )

        background_tasks.add_task(
            people_collector.handle_submit_pipeline_run_artifacts,
            request=request_obj,
        )

        logger.info(
            f"[{pipeline_run_id}] Total endpoint time: {time.time() - start_time:.3f}s"
        )
        return {"pipeline_run_id": pipeline_run_id, "status": "processing"}

    @router.post(
        "/{pipeline_run_id}/cancel",
        summary="Cancel a running pipeline run",
        description="Cancel the Temporal workflow for this pipeline run.",
    )
    async def cancel_pipeline_run_endpoint(
        pipeline_run_id: str,
        user: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.ADMINS)
        ),
    ):
        pipeline_run = await get_pipeline_run(pipeline_run_id)
        if not pipeline_run:
            return JSONResponse(
                content=ErrorResponse(error="Pipeline run not found").model_dump(),
                status_code=404,
            )
        try:
            await temporal_service.cancel_workflow(pipeline_run["jurisdiction_ocdid"])
        except Exception as e:
            logger.exception(f"Error cancelling workflow: {e}")
            return JSONResponse(
                content=ErrorResponse(error="Failed to cancel workflow").model_dump(),
                status_code=500,
            )
        await update_pipeline_run_status(
            run_id=pipeline_run_id, status=PipelineRunStatus.CANCELLED, progress=None
        )
        # Cancelling settles the proposal too. Stopping a scrape is a person deciding it will
        # not be published, which is what dismissal means. A run cancelled before ingest minted
        # none, so there is nothing to settle.
        minted = pipeline_run.get("changeset_id")
        if minted:
            user_id = await database.users.get_user_id_by_provider(
                user.provider, user.provider_user_id
            )
            await dismiss_changeset(
                minted, DismissalReason.CANCELLED, resolved_by_user_id=user_id
            )
        return {"pipeline_run_id": pipeline_run_id, "status": PipelineRunStatus.CANCELLED}

    @router.get(
        "/{pipeline_run_id}/temporal-workflow-state",
        summary="What a running scrape's workflow is doing",
        description=(
            "Live Temporal state for a scrape still in flight: the pending activity, its "
            "attempt, and why the last one failed. Returns null data when nothing is running "
            "— a finished run has nothing to say that its status does not say better."
        ),
    )
    async def get_temporal_workflow_state_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.ADMINS)
        ),
    ):
        pipeline_run = await get_pipeline_run(pipeline_run_id)
        if not pipeline_run:
            return JSONResponse(
                content=ErrorResponse(error="Pipeline run not found").model_dump(),
                status_code=404,
            )
        try:
            state = await temporal_service.describe_workflow(pipeline_run["jurisdiction_ocdid"])
        except Exception as e:
            # Diagnostics must not take the page down with them: a maintainer looking at a
            # stuck scrape still needs the history that renders beside this.
            logger.warning(f"Could not describe workflow for {pipeline_run_id}: {e}")
            return {"data": None}
        return {"data": asdict(state) if state else None}

    @router.get(
        "/active",
        summary="List currently active (non-terminal) pipeline runs, optionally filtered by state",
    )
    async def get_active_pipeline_runs_endpoint(
        state_code: Optional[str] = None,
        page: int = 1,
        per_page: int = 25,
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.CONTRIBUTORS)
        ),
    ):
        pipeline_runs, total = await get_active_pipeline_runs(
            state_code=state_code, page=page, per_page=per_page
        )
        for run in pipeline_runs:
            run["jurisdiction_path"] = run["jurisdiction_ocdid"]
        return {
            "data": pipeline_runs,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": math.ceil(total / per_page) if total else 1,
        }

    @router.get("/issues/counts", summary="Count pending issues grouped by issue_type")
    async def get_issue_counts_endpoint(
        *,
        state_code: Optional[str] = None,
        kind: str = PIPELINE_RUN_ISSUES,
        # Run issues only: a changeset's issues belong to no one pipeline.
        pipeline_kind: Optional[PipelineRunKind] = None,
        outcome: list[PipelineOutcome] = Query([], description="Run issues only: the pipeline's outcome"),
        running: bool = Query(False, description="Run issues only: a run of that pipeline is in flight"),
        q: Optional[str] = Query(None, description="Run issues only: part of a jurisdiction's name"),
        jurisdiction_ocdid: Optional[str] = Query(None, description="One jurisdiction's issues only"),
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        if kind == PIPELINE_RUN_ISSUES:
            cell_filter = issue_cell_filter(state_code=state_code, name_query=q, outcomes=outcome, running=running)
            counts = await get_run_issue_counts(
                state_code=state_code,
                pipeline_kind=pipeline_kind,
                cell_filter=cell_filter,
                jurisdiction_ocdid=jurisdiction_ocdid,
            )
            return {"data": counts}
        return {
            "data": await get_changeset_issue_counts(state_code=state_code, jurisdiction_ocdid=jurisdiction_ocdid)
        }

    @router.get(
        "/issues",
        summary="List review issues (unrecognized roles, dead URLs, etc.) with pagination",
        response_model=IssuesPage,
    )
    async def get_review_issues_endpoint(
        *,
        tags: Optional[str] = None,
        page: int = 1,
        per_page: int = 20,
        sort: str = "desc",
        state_code: Optional[str] = None,
        show_archived: bool = False,
        kind: str = PIPELINE_RUN_ISSUES,
        pipeline_kind: Optional[PipelineRunKind] = None,
        outcome: list[PipelineOutcome] = Query([], description="Run issues only: the pipeline's outcome"),
        running: bool = Query(False, description="Run issues only: a run of that pipeline is in flight"),
        q: Optional[str] = Query(None, description="Run issues only: part of a jurisdiction's name"),
        jurisdiction_ocdid: Optional[str] = Query(None, description="One jurisdiction's issues only"),
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ) -> IssuesPage:
        issue_types = [t.strip() for t in tags.split(",")] if tags else []
        sort_desc = sort != "asc"
        if kind == PIPELINE_RUN_ISSUES:
            run_rows, total = await get_run_issues_page(
                issue_types,
                page,
                per_page,
                sort_desc=sort_desc,
                state_code=state_code,
                show_archived=show_archived,
                pipeline_kind=pipeline_kind,
                cell_filter=issue_cell_filter(state_code=state_code, name_query=q, outcomes=outcome, running=running),
                jurisdiction_ocdid=jurisdiction_ocdid,
            )
            return IssuesPage(data=run_rows, total=total)
        changeset_rows, total = await get_changeset_issues_page(
            issue_types,
            page,
            per_page,
            sort_desc,
            state_code=state_code,
            show_archived=show_archived,
            jurisdiction_ocdid=jurisdiction_ocdid,
        )
        return IssuesPage(data=changeset_rows, total=total)

    @router.post(
        "/issues/{issue_id}/resolve",
        summary="Mark a review issue as resolved",
    )
    async def resolve_review_issue_endpoint(
        issue_id: str,
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        issue = await get_issue_by_id(issue_id)
        if issue is None:
            raise HTTPException(status_code=404)
        await resolve_issue(issue_id)
        return {"data": None}

    @router.post(
        "/issues/{issue_id}/dismiss",
        summary="Dismiss a review issue without opening a PR",
    )
    async def dismiss_review_issue_endpoint(
        issue_id: str,
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        issue = await get_issue_by_id(issue_id)
        if issue is None:
            raise HTTPException(status_code=404)
        await resolve_issue(issue_id)
        return {"data": None}

    @router.post(
        "/issues/dismiss",
        summary="Dismiss several issues at once",
    )
    async def dismiss_review_issues_endpoint(
        request: DismissPipelineIssuesRequest,
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        """Ids already settled are not counted rather than raising: a 404 for one row would
        lose the rest of the batch."""
        dismissed = await resolve_issues(request.issue_ids)
        return {"data": DismissPipelineIssuesResponse(dismissed=dismissed).model_dump()}

    @router.patch(
        "/issues/{issue_id}/flag",
        summary="Set or clear the in-progress flag on a review issue",
    )
    async def flag_review_issue_endpoint(
        issue_id: str,
        request: FlagPipelineIssueRequest,
        _: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        issue = await get_issue_by_id(issue_id)
        if issue is None:
            raise HTTPException(status_code=404)
        await set_issue_flagged(issue_id, request.is_flagged)
        return {"data": None}

    @router.get(
        "/issues/{issue_id}/details",
        summary="Per-request source context for a review issue (lazy-load for modal)",
    )
    async def get_review_issue_details_endpoint(
        issue_id: str,
        identity: Identity = Depends(
            require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS)
        ),
    ):
        issue = await get_issue_by_id(issue_id)
        if issue is None:
            raise HTTPException(status_code=404)

        # One changeset at most now, and none at all for a run that died before ingest.
        raw = await get_issue_changeset_details(
            [issue.changeset_id] if issue.changeset_id else []
        )
        pipeline_run_id = issue.pipeline_run_id if isinstance(issue, RunIssueRow) else None

        is_admin = has_at_least(identity.role, UserRole.ADMINS)

        if not issue.changeset_id:
            # A run-level issue names its run; `issue_key` used to carry that id.
            base_rows = [
                _build_request_row(raw[0])
                if raw
                else {
                    "changeset_id": issue.changeset_id or pipeline_run_id,
                    "pipeline_run_id": pipeline_run_id,
                }
            ]
        else:
            base_rows = [_build_request_row(r) for r in raw]

        rows = []
        for row in base_rows:
            # The debug bucket is keyed by the run, which exists before any changeset does.
            run_id = row.get("pipeline_run_id")
            folder = row.get("jurisdiction_path")
            debug_key_base = (
                f"{run_id}/data_source/{folder}" if (run_id and folder) else None
            )
            rows.append(
                {
                    **row,
                    "pipeline_run_log_url": storage_service.get_presigned_url_cached(
                        buckets.DEBUG, f"{debug_key_base}/pipeline_run.log"
                    )
                    if (debug_key_base and is_admin)
                    else None,
                    "pipeline_run_context_url": storage_service.get_presigned_url_cached(
                        buckets.DEBUG,
                        f"{debug_key_base}/pipeline_run_context.json",
                    )
                    if (debug_key_base and is_admin)
                    else None,
                    "debug_url": storage_service.get_bucket_url(
                        buckets.DEBUG, run_id
                    )
                    if (is_admin and run_id)
                    else None,
                }
            )
        return {"data": rows}

    @router.get(
        "/{pipeline_run_id}/status",
        summary="Get pipeline run status and progress",
        description="Retrieve the progress of a specific pipeline run by its run ID.",
        response_model=GetPipelineRunStatusResponse,
        responses={
            404: {"model": ErrorResponse, "description": "Pipeline run not found"}
        },
    )
    async def get_pipeline_run_status_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(
            require_route_access(RouteCategory.AUTHENTICATED, service_key=ServiceKey.ACCEPTED)
        ),
    ):
        response = await get_pipeline_run_status(pipeline_run_id)
        if not response:
            return JSONResponse(
                content=ErrorResponse(error="Pipeline run not found").model_dump(),
                status_code=404,
            )

        return GetPipelineRunStatusResponse(
            pipeline_run_id=pipeline_run_id,
            status=response["status"],
            progress=response["progress"],
        )

    @router.get(
        "/{pipeline_run_id}/context/upload-url",
        summary="Get a presigned PUT URL for uploading paused workflow context",
        include_in_schema=False,
    )
    async def get_context_upload_url_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        key = f"{pipeline_run_id}/paused_context.json"
        url = storage_service.get_presigned_put_url(PAUSED_CONTEXT_BUCKET, key)
        return {"url": url}

    @router.get(
        "/{pipeline_run_id}/context/download-url",
        summary="Get a presigned GET URL for downloading paused workflow context",
        include_in_schema=False,
    )
    async def get_context_download_url_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        key = f"{pipeline_run_id}/paused_context.json"
        url = storage_service.get_presigned_url_cached(PAUSED_CONTEXT_BUCKET, key)
        return {"url": url}

    @router.delete(
        "/{pipeline_run_id}/context",
        summary="Delete paused workflow context from storage",
        include_in_schema=False,
    )
    async def delete_context_endpoint(
        pipeline_run_id: str,
        _: Identity = Depends(require_route_access(RouteCategory.SERVICE)),
    ):
        key = f"{pipeline_run_id}/paused_context.json"
        storage_service.delete_object(PAUSED_CONTEXT_BUCKET, key)
        return {"pipeline_run_id": pipeline_run_id}

    return router
