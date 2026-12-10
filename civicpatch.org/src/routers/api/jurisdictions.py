import urllib.parse

import database.changesets as changesets
import database.jurisdictions as database
import environment
import lib.cache as cache_service
import services.roster_edits as roster_edits
import services.jurisdiction_pull_request as jurisdiction_pr_service
import services.jurisdiction_scrape_candidate as candidate_service
import services.extras_organizations as extras_organizations_service
import services.government_form as government_form_service
import services.jurisdiction_extras as jurisdiction_extras_service
import services.roster_source_urls as roster_source_urls_service
from database.users import SYSTEM_USER_ID
from core.government_form_source import FormSourceRefused
from core.page_urls import jurisdiction_page_url
from core.jurisdiction_search import build_fuzzy_tokens, build_tsquery
from core.people_edits import PeopleValidationError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from core.jurisdiction_patch import build_patch
from lib.auth import get_optional_person, is_service_key, require_route_access
from pydantic import BaseModel, field_validator
from schemas.common import Identity, RouteCategory, ServiceKey, UserRole, has_at_least
from schemas.jurisdictions import (
    JurisdictionPullRequestRequest,
    JurisdictionRosterEditRequest,
    JurisdictionsByOcdidsRequest,
    JurisdictionSearchResponse,
    JurisdictionSearchResult,
    PaginationLinks,
)
from schemas.pagination import paginated_response, pagination_offset
from shared.schemas import JurisdictionExtras, JurisdictionLevel

# Typeahead returns a short list plus the true match count; refinement narrows it rather
# than paging. MAX caps what a caller can ask for.
DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50

# State rows exist to supply state names to search_text; they are never results.
# Annotated list[str] because list is invariant — list[JurisdictionLevel] is not a
# list[str], even though every JurisdictionLevel is one.
SEARCHABLE_LEVELS: list[str] = [JurisdictionLevel.LOCAL, JurisdictionLevel.COUNTIES]

SEARCH_PATH = "/api/v1/jurisdictions/search"

# Jurisdictions change only on sync, so a short TTL is enough and no invalidation is
# wired up: a query-keyed cache has unbounded cardinality and no single key to drop.
# Accepted cost is up to this many seconds of staleness after a sync.
SEARCH_CACHE_TTL_SECONDS = 60


def _normalized_query(query: str) -> str:
    # Same tokenizer the search itself uses, so "Seattle, WA" and "seattle  wa" share a
    # cache entry. Used for the links too — keying on one spelling while embedding
    # another would serve a hit whose next/prev pointed at a different search.
    return " ".join(build_fuzzy_tokens(query))


def _search_cache_key(query: str, limit: int, page: int) -> str:
    return f"jurisdiction_search:{query}:{limit}:{page}"


def _search_link(query: str, limit: int, page: int) -> str:
    # q is carried through: a next/prev link without it would page a different search.
    params = urllib.parse.urlencode({"q": query, "limit": limit, "page": page})
    return f"{SEARCH_PATH}?{params}"


def _search_links(
    query: str, limit: int, page: int, next_skip: int, total_items: int
) -> PaginationLinks:
    return PaginationLinks(
        prev=_search_link(query, limit, page - 1) if page > 1 else "",
        next=_search_link(query, limit, page + 1) if next_skip < total_items else "",
        **{"self": _search_link(query, limit, page)},
    )


def _empty_search_response(
    query: str, limit: int, page: int
) -> JurisdictionSearchResponse:
    return JurisdictionSearchResponse(
        total_items=0,
        page=page,
        total_pages=0,
        limit=limit,
        data=[],
        links=_search_links(query, limit, page, 0, 0),
    )


async def search_in_state(
    state: str, q: str, limit: int, offset: int
) -> tuple[int, list[JurisdictionSearchResult]]:
    """The state-scoped search the route serves; the MCP `find_jurisdiction` tool calls it too."""
    total_items, jurisdictions = await database.search_jurisdictions(state, q, limit, offset)
    results = [
        JurisdictionSearchResult(
            jurisdiction_ocdid=j["jurisdiction_ocdid"],
            level="local",
            name=j.get("name", ""),
            display_name=j.get("display_name"),
            population=j.get("population"),
            url=j.get("url"),
            parent_names=j.get("parent_names", []),
        )
        for j in jurisdictions
    ]
    return total_items, results


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get("")
    async def get_jurisdiction_data_endpoint(
        jurisdiction_ocdid: str = Query(
            ..., description="The OCD ID of the jurisdiction"
        ),
        with_geom: bool = False,
    ):
        jurisdiction_data = await database.get_jurisdiction(
            jurisdiction_ocdid, with_geom
        )

        if jurisdiction_data is None or jurisdiction_data.get("data") is None:
            raise HTTPException(status_code=404, detail="Jurisdiction not found")

        details = await government_form_service.jurisdiction_details_fields(jurisdiction_ocdid)
        response = {
            "data": jurisdiction_data["data"],
            "last_collected_at": jurisdiction_data.get("last_collected_at"),
            "page_url": jurisdiction_page_url(environment.instance_url(), jurisdiction_ocdid),
            **details.model_dump(),
        }

        if with_geom:
            response["geo_center"] = jurisdiction_data.get("geo_center")

        return response

    @router.get("/available")
    async def list_available_jurisdictions_endpoint(
        state: str,
        num_jurisdictions: int = 10,
    ):
        try:
            candidates = await candidate_service.get_scrape_candidates(
                state, num_jurisdictions
            )
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
        return {"jurisdictions": candidates}

    @router.get("/states")
    async def get_jurisdiction_states_endpoint():
        states = await database.get_states_with_names()

        return {"total_items": len(states), "data": states}

    @router.get("/geojson")
    async def get_geojson_by_point_endpoint(
        lat: float,
        long: float,
        zoom: int | None = None,
    ):
        """
        Return a GeoJSON FeatureCollection of matching geometries near the given point.
        Each Feature includes properties.jurisdiction_ocdid and properties.geoid.
        The optional zoom parameter narrows the search radius for client tiled requests.
        """
        try:
            results = await database.get_geojson_by_latlong(lat, long, zoom)
        except Exception:
            raise HTTPException(status_code=500, detail="Database error")

        features = []
        for item in results.get("results", []):
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "jurisdiction_ocdid": item.get("jurisdiction_ocdid"),
                        "geoid": item.get("geoid"),
                        "distance_m": item.get("distance_m"),
                    },
                    "geometry": item.get("geojson"),
                }
            )

        return {
            "type": "FeatureCollection",
            "features": features,
            "buffer_m": results.get("buffer_m"),
        }

    @router.post("/by-ocdids")
    async def get_jurisdictions_by_ocdids_endpoint(body: JurisdictionsByOcdidsRequest):
        results = await database.get_jurisdictions_by_ocdids(body.ocdids)
        return {"data": results}

    @router.post("/{jurisdiction_ocdid:path}/pull_requests", status_code=201, include_in_schema=False)
    async def open_jurisdiction_pull_request(
        jurisdiction_ocdid: str,
        body: JurisdictionPullRequestRequest,
        identity: Identity = Depends(
            require_route_access(
                RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.ACCEPTED
            )
        ),
    ):
        """Open a pull request changing the jurisdiction's entry in the jurisdictions repo. It
        waits there for a person to merge or close it; the label says who asked."""
        if is_service_key(identity):
            author_user_id = SYSTEM_USER_ID
        elif identity.user_id is None:
            raise HTTPException(status_code=401, detail="Sign in to open a pull request.")
        else:
            author_user_id = identity.user_id
        label = jurisdiction_pr_service.label_for(author_user_id, identity.role)
        if label is None:
            raise HTTPException(status_code=403, detail="Opening a pull request needs a maintainer.")
        # exclude_unset: a field left out stays as it is, and an explicit null clears it.
        edit = jurisdiction_pr_service.JurisdictionEdit(
            patch=build_patch(body.model_dump(exclude_unset=True)),
            sources=body.sources,
        )
        try:
            opened = await jurisdiction_pr_service.open_jurisdiction_pull_request(
                jurisdiction_ocdid, edit, label, author_user_id
            )
        except jurisdiction_pr_service.UnknownJurisdiction:
            raise HTTPException(status_code=404, detail=f"No such jurisdiction: {jurisdiction_ocdid}")
        except jurisdiction_pr_service.NothingToChange as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except jurisdiction_pr_service.PullRequestAlreadyOpen as exc:
            raise HTTPException(status_code=409, detail=f"A pull request is already open: {exc.args[0]}")
        except jurisdiction_pr_service.PullRequestFailed as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        return {"data": opened.model_dump()}

    # `:path` because an ocdid carries slashes. The literal suffix anchors it, so this cannot
    # swallow the sibling routes.
    @router.post("/{jurisdiction_ocdid:path}/roster-edits", include_in_schema=False)
    async def edit_jurisdiction_roster_endpoint(
        jurisdiction_ocdid: str,
        body: JurisdictionRosterEditRequest,
        user: Identity = Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        """One hand edit to a jurisdiction's roster, as one changeset.

        POST rather than PATCH because each call creates a changeset, and the id comes back:
        undoing the edit is rolling that changeset back.
        """
        if not body.changeset_id and not has_at_least(user.role, UserRole.MAINTAINERS):
            raise HTTPException(
                status_code=403,
                detail="Editing the published roster needs a maintainer.",
            )
        try:
            if body.changeset_id:
                changeset_id = await roster_edits.edit_in_review(
                    jurisdiction_ocdid, body.people, user.user_id, body.changeset_id
                )
            else:
                changeset_id = await roster_edits.edit_published_roster(
                    jurisdiction_ocdid, body.people, user.user_id
                )
        except PeopleValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.failures)
        except roster_edits.UnknownPost as exc:
            raise HTTPException(status_code=404, detail=f"No such post: {exc.args[0]}")
        except roster_edits.AnonymousEdit:
            raise HTTPException(status_code=401, detail="Sign in to record an edit.")
        return {"data": {"changeset_id": changeset_id}}

    @router.get("/search")
    async def search_jurisdictions_endpoint(
        q: str = "",
        state: str = "",
        level: str = "",
        limit: int = Query(DEFAULT_SEARCH_LIMIT, ge=1, le=MAX_SEARCH_LIMIT),
        page: int = Query(1, ge=1),
    ) -> JurisdictionSearchResponse:
        # `level` limits the jurisdiction level(s), e.g. "local" or "local,counties".
        # Defaults to both local and counties when empty.
        levels = (
            [l.strip() for l in level.split(",") if l.strip()]
            if level
            else SEARCHABLE_LEVELS
        )

        # A `state` filter scopes the search to a single state (used by the
        # config editor's locality picker). Without it, searches nationwide.
        if state:
            total_items, results = await search_in_state(state, q, limit, (page - 1) * limit)
            return JurisdictionSearchResponse(
                total_items=total_items,
                page=page,
                total_pages=(total_items + limit - 1) // limit if limit > 0 else 1,
                limit=limit,
                data=results,
                links=PaginationLinks.model_validate(
                    {
                        "prev": f"/api/v1/jurisdictions/search?{urllib.parse.urlencode({'q': q, 'state': state, 'limit': limit, 'page': page - 1})}"
                        if page > 1
                        else "",
                        "next": f"/api/v1/jurisdictions/search?{urllib.parse.urlencode({'q': q, 'state': state, 'limit': limit, 'page': page + 1})}"
                        if (page * limit) < total_items
                        else "",
                        "self": f"/api/v1/jurisdictions/search?{urllib.parse.urlencode({'q': q, 'state': state, 'limit': limit, 'page': page})}",
                    }
                ),
            )

        normalized = _normalized_query(q)
        tsquery = build_tsquery(q)
        if not tsquery:
            return _empty_search_response(normalized, limit, page)

        cache_key = _search_cache_key(normalized, limit, page)
        cached = await cache_service.get_cached(cache_key)
        if cached:
            return JurisdictionSearchResponse(**cached)

        skip = (page - 1) * limit
        total_items, results = await database.search_jurisdictions_by_text(
            tsquery, levels, limit, skip
        )
        if total_items == 0:
            total_items, results = await database.search_jurisdictions_fuzzy(
                build_fuzzy_tokens(q), levels, limit, skip
            )
        response = JurisdictionSearchResponse(
            total_items=total_items,
            page=page,
            total_pages=(total_items + limit - 1) // limit,
            limit=limit,
            data=results,
            links=_search_links(
                normalized, limit, page, skip + len(results), total_items
            ),
        )
        await cache_service.set_cached(
            cache_key,
            response.model_dump(mode="json", by_alias=True),
            SEARCH_CACHE_TTL_SECONDS,
        )
        return response

    # The house pagination shape: `page` + `per_page` in, `paginated_response`'s
    # `{total_items, page, total_pages, data}` out — 9 of 12 paged endpoints take these params
    # and 5 return this envelope.
    @router.get("/activity")
    async def get_jurisdiction_activity_endpoint(
        jurisdiction_ocdid: str = Query(
            ..., description="The OCD ID of the jurisdiction"
        ),
        page: int = Query(1, ge=1),
        per_page: int = Query(database.DEFAULT_ACTIVITY_LIMIT, ge=1, le=100),
        identity: Identity | None = Depends(get_optional_person),
    ):
        total, activity = await database.get_jurisdiction_activity(
            jurisdiction_ocdid,
            limit=per_page,
            offset=pagination_offset(page, per_page),
            with_costs=identity is not None and has_at_least(identity.role, UserRole.ADMINS),
        )
        return paginated_response(total, page, per_page, activity)

    # Public, like the activity it summarises: the jurisdiction page is public and each action
    # gates itself. This is the whole-activity fetch that page used to do, narrowed to the rows
    # it actually derives from.
    @router.get("/in-flight")
    async def get_jurisdiction_in_flight_endpoint(
        jurisdiction_ocdid: str = Query(
            ..., description="The OCD ID of the jurisdiction"
        ),
    ):
        return {"data": await changesets.get_in_flight(jurisdiction_ocdid)}

    # Public: the urls are already on the public roster's memberships.
    @router.get("/{jurisdiction_ocdid:path}/roster-source-urls")
    async def get_roster_source_urls_endpoint(jurisdiction_ocdid: str):
        groups = await roster_source_urls_service.get_roster_source_urls(jurisdiction_ocdid)
        return {"data": [group.model_dump() for group in groups]}

    # Every edit of a jurisdiction field: maintainers and the service key (README, Permissions).
    @router.patch("/{jurisdiction_ocdid:path}", include_in_schema=False)
    async def patch_jurisdiction_extras_endpoint(
        jurisdiction_ocdid: str,
        body: JurisdictionExtras,
        identity: Identity = Depends(require_route_access(RouteCategory.TEAM_REQUIRED, UserRole.MAINTAINERS, ServiceKey.ACCEPTED)),
    ):
        if not is_service_key(identity) and identity.user_id is None:
            raise HTTPException(status_code=401, detail="Sign in to edit the jurisdiction.")
        try:
            await jurisdiction_extras_service.save_jurisdiction_extras(jurisdiction_ocdid, body, identity.user_id)
        except jurisdiction_extras_service.UNKNOWN_JURISDICTION:
            raise HTTPException(status_code=404, detail=f"No such jurisdiction: {jurisdiction_ocdid}")
        except government_form_service.SetByPerson as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except (government_form_service.GovernmentFormNotAtLevel, FormSourceRefused, extras_organizations_service.UnknownRole) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        details = await government_form_service.jurisdiction_details_fields(jurisdiction_ocdid)
        return {"data": details.model_dump(mode="json")}

    return router
