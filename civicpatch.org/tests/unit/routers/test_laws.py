"""`/api/v1/jurisdictions/{ocdid}/laws`: the HTTP contract of setting one place's law of a kind, and removing one."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

import services.laws as laws_service
from lib.auth import get_optional_user
from routers.api import laws as laws_router
from schemas.common import Identity, UserRole
from schemas.laws import LawSave, SavedLaws
from shared.schemas import SavedLaw

pytestmark = pytest.mark.unit

OCDID = "ocd-jurisdiction/country:us/state:ca/place:fresno/government"
URL = f"/jurisdictions/{OCDID}/laws"
BODY = {"kind": "code", "url": "https://library.municode.com/ca/fresno"}
SAVED = SavedLaw(id="row-1", jurisdiction_ocdid=OCDID, added_by_user_id="user-789", **BODY)
ADDED = SavedLaws(added=[SAVED], changed=[], unchanged=[])


def _person(role: UserRole):
    return lambda: Identity(type="session", provider="github", provider_user_id="u3", email="m@x.com", role=role, user_id="user-789")


def _service_key():
    return Identity(type="service_api_key", provider="system", provider_user_id="service_api_key", email=None)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(laws_router.get_router())
    return TestClient(app)


def test_a_maintainers_save_is_theirs_for_the_paths_place_and_answers_the_law(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "save_laws", new=AsyncMock(return_value=ADDED)) as save:
        response = client.put(URL, json=BODY)

    assert response.status_code == 200, response.text
    assert response.json() == {"data": SAVED.model_dump(mode="json")}
    save.assert_awaited_once_with([LawSave(jurisdiction_ocdid=OCDID, **BODY)], "user-789")


@pytest.mark.parametrize("body", [{"kind": "charter", "url": "javascript:alert(1)"}, {"kind": "charter"}])
def test_a_missing_or_non_web_link_is_a_422_before_the_service(client, body):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "save_laws", new=AsyncMock(return_value=ADDED)) as save:
        response = client.put(URL, json=body)

    assert response.status_code == 422
    save.assert_not_awaited()


@pytest.mark.parametrize(
    "error,status",
    [
        (laws_service.UnknownJurisdiction(OCDID), 404),
        (laws_service.DuplicateLaw("already has a code"), 409),
    ],
)
def test_each_refusal_of_a_save_has_its_status(client, error, status):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "save_laws", new=AsyncMock(side_effect=error)):
        response = client.put(URL, json=BODY)

    assert response.status_code == status


def test_a_removal_answers_with_no_data(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "remove_law", new=AsyncMock()) as remove:
        response = client.delete(f"{URL}/row-1")

    assert response.json() == {"data": None}
    remove.assert_awaited_once_with(OCDID, "row-1", "user-789")


def test_removing_an_unknown_law_is_a_404(client):
    client.app.dependency_overrides[get_optional_user] = _person(UserRole.MAINTAINERS)
    with patch.object(laws_service, "remove_law", new=AsyncMock(side_effect=laws_service.UnknownLaw("No law row-9"))):
        response = client.delete(f"{URL}/row-9")

    assert response.status_code == 404


ROUTES = [
    ("save_laws", "PUT", URL, BODY),
    ("remove_law", "DELETE", f"{URL}/row-1", None),
]


@pytest.mark.parametrize("caller", [_service_key, _person(UserRole.CONTRIBUTORS)])
@pytest.mark.parametrize("service_function,method,url,body", ROUTES)
def test_only_a_maintainer_reaches_the_service(client, caller, service_function, method, url, body):
    client.app.dependency_overrides[get_optional_user] = caller
    with patch.object(laws_service, service_function, new=AsyncMock()) as called:
        response = client.request(method, url, json=body)

    assert response.status_code == 403
    called.assert_not_awaited()
