import re
import uuid
from datetime import date
from typing import Optional

import database.jurisdictions as jurisdictions_db
import database.membership_history as membership_history_db
import database.people as database
import environment
import shared.utils.id_utils
import shared.utils.name_utils
from core.page_urls import jurisdiction_page_url
from fastapi import APIRouter, Depends, HTTPException, Query
from lib.auth import require_route_access
from pydantic import BaseModel
from schemas.common import Identity, RouteCategory, ServiceKey
from schemas.pagination import paginated_response, pagination_offset
from services.claims import claims_for_people
from shared.schemas import Person
from shared.utils.person_id_utils import resolve_people_ids


class BatchPersonRequest(BaseModel):
    id: Optional[str]
    name: str
    email: Optional[str]


class PeopleBatchResolveRequest(BaseModel):
    jurisdiction_ocdid: str
    people: list[BatchPersonRequest]
    with_data: bool = False


def _to_people(rows: list[dict]) -> list[Person]:
    return [Person(**row) for row in rows]


async def current_roster(jurisdiction_ocdid: str) -> dict:
    """The public roster read; the MCP `get_jurisdiction_people` tool calls it too."""
    people = await database.get_roster(jurisdiction_ocdid=jurisdiction_ocdid)
    return _roster_response(jurisdiction_ocdid, people)


def _roster_response(jurisdiction_ocdid: str, people: list[dict]) -> dict:
    # The roster's own page, the jurisdiction's; each person there links to their own.
    page_url = jurisdiction_page_url(environment.instance_url(), jurisdiction_ocdid)
    return {"data": _to_people(people), "page_url": page_url}


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get("")
    async def list_people_endpoint(
        jurisdiction_ocdid: str,
        as_of: date | None = None,
    ):
        """One jurisdiction's seated roster. Public, because it is the public page's own data.

        Unpaged on purpose: a roster is bounded by how many seats a government has, and the
        largest in the database is eighteen. Bulk reads belong on `/bulk`, which is paged.
        `as_of` reads the roster as it stood at the end of that UTC day; without it, today's.
        """
        if as_of is None:
            return await current_roster(jurisdiction_ocdid)
        people = await membership_history_db.get_roster_on(jurisdiction_ocdid, as_of)
        return _roster_response(jurisdiction_ocdid, people)

    @router.get("/claims", include_in_schema=False)
    async def list_claims_endpoint(
        jurisdiction_ocdid: str,
        _: Identity = Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        """Every claim on this jurisdiction's roster, keyed by person id.

        Its own route rather than a field on `GET ""`, which is public: a claim carries
        `created_by_name`, so folding it in would tell anonymous visitors who edited which
        field of which official. Signed-in only, and the page asks for it only where the
        editor is offered.
        """
        people = await database.get_roster(jurisdiction_ocdid=jurisdiction_ocdid)
        return {
            "data": await claims_for_people(
                [person["id"] for person in people if person.get("id")]
            )
        }

    @router.get("/bulk", include_in_schema=False)
    async def bulk_people_endpoint(
        state: str,
        page: int = Query(1, ge=1),
        # Higher than /directory's 20: this is the bulk read, and a state is thousands.
        per_page: int = Query(200, ge=1, le=500),
        _: Identity = Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        """A whole state's seated roster, paged.

        One request per page instead of one per jurisdiction — Washington is 281 jurisdictions
        and 1,416 seated people. Signed-in rather than public: the same rows are readable a
        jurisdiction at a time, but handing out a state in one call is a different thing to
        offer anonymously.
        """
        if not re.fullmatch(r"[A-Za-z]{2}", state):
            raise HTTPException(
                status_code=400, detail="state must be a two-letter code, e.g. 'wa'"
            )
        total, people = await database.get_roster_page(
            None, state.lower(), per_page, pagination_offset(page, per_page)
        )
        return paginated_response(total, page, per_page, _to_people(people))

    @router.get("/search", include_in_schema=False)
    async def search_people_endpoint(
        jurisdiction_ocdid: str,
        _: Identity = Depends(
            require_route_access(RouteCategory.AUTHENTICATED, service_key=ServiceKey.ACCEPTED)
        ),
    ):
        """Everyone we hold here, seated or not.

        The `status` filter is gone with the column it named. Whether somebody currently holds
        a seat is a memberships question, and this endpoint's job is to find a person.
        """
        people = await database.get_person_models(jurisdiction_ocdid)
        return {"data": people}

    @router.get("/geo")
    async def list_people_by_geo_endpoint(
        lat: float,
        long: float,
    ):
        people = await jurisdictions_db.get_people_by_geo(lat, long)
        return {"data": people}

    @router.get("/directory", include_in_schema=False)
    async def list_directory_endpoint(
        jurisdiction_ocdid: str,
        page: int = Query(1, ge=1),
        per_page: int = Query(20, ge=1, le=100),
        _: Identity = Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        total, people = await database.get_people_page(
            jurisdiction_ocdid, per_page, pagination_offset(page, per_page)
        )
        return paginated_response(total, page, per_page, people)

    @router.get("/{person_id}/memberships")
    async def get_person_memberships_endpoint(person_id: uuid.UUID):
        """One person and every period they were listed, open and closed, newest first."""
        person_key = str(person_id)
        people = await database.get_people_by_ids([person_key])
        person = people.get(person_key)
        if person is None:
            raise HTTPException(status_code=404, detail="person not found")
        periods = await membership_history_db.get_for_person(person_key)
        return {"data": {"person": person, "memberships": periods}}

    @router.post("/batch-resolve", include_in_schema=False)
    async def batch_resolve_people_endpoint(
        request: PeopleBatchResolveRequest,
        _: Identity = Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        people = await database.get_person_models(request.jurisdiction_ocdid)
        identities = shared.utils.name_utils.person_list_to_identities(people)

        people_to_resolve = [p.model_dump() for p in request.people]
        results = resolve_people_ids(people_to_resolve, people, identities)

        if request.with_data:
            people_by_id = {getattr(p, "id", None): p for p in people}
            for result in results:
                if result["person"] is None and result["id"]:
                    result["person"] = people_by_id.get(result["id"])

        return {"data": results}

    @router.post("/generate-id", include_in_schema=False)
    async def generate_person_id(
        _: Identity = Depends(require_route_access(RouteCategory.AUTHENTICATED)),
    ):
        return {"data": {"person_id": uuid.uuid4()}}

    return router
