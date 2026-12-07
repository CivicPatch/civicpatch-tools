import asyncio

import database.activity as database
import database.activity_lines as activity_lines_database
from core.activity_feed import activity_types_for, fold_lines, includes_runs
from fastapi import APIRouter, Depends, Query
from lib.auth import require_route_access
from lib.person_field_labels import read_person_field_labels
from schemas.activity import ActivityKind, ActivityLineCounts, ActivityWho, PublicPublication
from schemas.common import RouteCategory
from schemas.pagination import paginated_response, pagination_offset


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get("", include_in_schema=False)
    async def get_activity_endpoint(
        who: ActivityWho = Query(ActivityWho.PEOPLE),
        kinds: list[ActivityKind] = Query(list(ActivityKind)),
        page: int = Query(1, ge=1),
        per_page: int = Query(20, ge=1, le=100),
        _user=Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        lines = await activity_lines_database.get_activity_lines(
            who,
            activity_types_for(kinds),
            include_runs=includes_runs(kinds),
            limit=per_page,
            offset=pagination_offset(page, per_page),
        )
        return paginated_response(lines.total, page, per_page, fold_lines(lines, read_person_field_labels()))

    @router.get("/counts", include_in_schema=False)
    async def get_activity_counts_endpoint(
        who: ActivityWho = Query(ActivityWho.PEOPLE),
        kinds: list[ActivityKind] = Query(list(ActivityKind)),
        _user=Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        def count(count_who: ActivityWho, count_kinds: list[ActivityKind]):
            return activity_lines_database.count_activity_lines(
                count_who, activity_types_for(count_kinds), include_runs=includes_runs(count_kinds)
            )

        whos = list(ActivityWho)
        all_kinds = list(ActivityKind)
        totals = await asyncio.gather(
            *(count(each, kinds) for each in whos),
            *(count(who, [kind]) for kind in all_kinds),
        )
        counts = ActivityLineCounts(
            who=dict(zip(whos, totals[: len(whos)], strict=True)),
            kinds=dict(zip(all_kinds, totals[len(whos) :], strict=True)),
        )
        return {"data": counts}

    @router.get("/recent-publications")
    async def get_recent_publications_endpoint(limit: int = Query(10, ge=1, le=50)):
        rows = await database.get_recent_publications(limit)
        return {"data": [PublicPublication(**row) for row in rows]}

    return router
