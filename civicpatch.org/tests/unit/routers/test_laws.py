"""`/api/v1/jurisdictions/{ocdid}/laws` and `/api/v1/law_lists`: the HTTP contract of one row at a time,
and of a whole list."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

import services.laws as laws_service
from lib.auth import get_optional_user
from routers.api import laws as laws_router
from schemas.common import Identity, UserRole
from schemas.law_lists import EntryProblem, EntryProblemKind, ListEntry, SavedList, SavedListSummary
from schemas.laws import SavedLaw

pytestmark = pytest.mark.unit

OCDID = "ocd-jurisdiction/country:us/state:ca/place:fresno/government"
URL = f"/jurisdictions/{OCDID}/laws"
BODY = {"kind": "code", "url": "https://library.municode.com/ca/fresno"}
SAVED = SavedLaw(id="row-1", jurisdiction_ocdid=OCDID, added_by_user_id="user-789", **BODY)
LIST_BODY = {
    "state": "ca",
    "kind": "code",
    "listed_by": "Municode",
    "listed_by_url": "https://library.municode.com/ca",
    "entries": [{"name": "Fresno", "url": "https://library.municode.com/ca/fresno"}],
}
LIST_ANSWER = SavedList(added=[], changed=[], unchanged_count=1, already_present=[], no_longer_listed=[])


def _person(role: UserRole):
    return lambda: Identity(type="session", provider="github", provider_user_id="u3", email="m@x.com", role=role, user_id="user-789")


def _service_key():
    return Identity(type="service_api_key", provider="system", provider_user_id="service_api_key", email=None)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(laws_router.get_router())
    return TestClient(app)


def test_a_maintainers_add_is_theirs(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "add_law", new=AsyncMock(return_value=SAVED)) as add:
        response = client.post(URL, json=BODY)

    assert response.status_code == 201, response.text
    assert response.json() == {"data": SAVED.model_dump(mode="json")}
    assert add.await_args.args[2] == "user-789"


def test_a_link_that_is_not_a_web_address_is_a_422_before_the_service(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "add_law", new=AsyncMock(return_value=SAVED)) as add:
        response = client.post(URL, json={"kind": "charter", "url": "javascript:alert(1)"})

    assert response.status_code == 422
    add.assert_not_awaited()


def test_a_maintainers_update_is_logged_as_theirs(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "update_law", new=AsyncMock(return_value=SAVED)) as update:
        response = client.put(f"{URL}/row-1", json=BODY)

    assert response.status_code == 200, response.text
    _, law_id, _, user_id = update.await_args.args
    assert (law_id, user_id) == ("row-1", "user-789")


@pytest.mark.parametrize(
    "error,status",
    [
        (laws_service.UnknownJurisdiction(OCDID), 404),
        (laws_service.UnknownLaw("No law row-9"), 404),
        (laws_service.DuplicateLaw("already lists a code"), 409),
    ],
)
def test_each_refusal_has_its_status(client, error, status):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "update_law", new=AsyncMock(side_effect=error)):
        response = client.put(f"{URL}/row-9", json=BODY)

    assert response.status_code == status


def test_a_removal_answers_with_no_data(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "remove_law", new=AsyncMock()):
        response = client.delete(f"{URL}/row-1")

    assert response.json() == {"data": None}


def test_a_maintainers_saved_list_is_theirs(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "save_law_list", new=AsyncMock(return_value=LIST_ANSWER)) as save:
        response = client.post("/law_lists", json=LIST_BODY)

    assert response.status_code == 200, response.text
    assert response.json() == {"data": LIST_ANSWER.model_dump(mode="json")}
    assert save.await_args.args[1] == "user-789"


def test_a_refused_list_is_a_422_naming_each_entry(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    problem = EntryProblem(entry=ListEntry(name="Dunes City"), problem=EntryProblemKind.NO_MATCH)
    refused = laws_service.ListRefused("ca", [problem])
    with patch.object(laws_service, "save_law_list", new=AsyncMock(side_effect=refused)):
        response = client.post("/law_lists", json=LIST_BODY)

    assert response.status_code == 422
    assert response.json()["detail"]["problems"] == [problem.model_dump(mode="json")]


def test_a_states_saved_lists_come_back(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    summary = SavedListSummary(listed_by="Municode", listed_by_url="https://library.municode.com/ca", kind="code", as_of=None, row_count=228)
    with patch.object(laws_service, "get_law_lists", new=AsyncMock(return_value=[summary])) as get:
        response = client.get("/law_lists", params={"state": "ca"})

    assert response.json() == {"data": [summary.model_dump(mode="json")]}
    get.assert_awaited_once_with("ca")


ROUTES = [
    ("add_law", "POST", URL, BODY),
    ("update_law", "PUT", f"{URL}/row-1", BODY),
    ("remove_law", "DELETE", f"{URL}/row-1", None),
    ("save_law_list", "POST", "/law_lists", LIST_BODY),
    ("get_law_lists", "GET", "/law_lists?state=ca", None),
]


@pytest.mark.parametrize("caller", [_service_key, _person(UserRole.CONTRIBUTORS)])
@pytest.mark.parametrize("service_function,method,url,body", ROUTES)
def test_only_a_maintainer_reaches_the_service(client, caller, service_function, method, url, body):
    client.app.dependency_overrides[get_optional_user] = caller
    with patch.object(laws_service, service_function, new=AsyncMock()) as called:
        response = client.request(method, url, json=body)

    assert response.status_code == 403
    called.assert_not_awaited()
