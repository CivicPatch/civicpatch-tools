from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers.api import memberships as memberships_router
from schemas.memberships import MembershipPeriod

_OCDID = "ocd-jurisdiction/country:us/state:or/county:marion/government"

_PERIOD = MembershipPeriod(
    id="m1",
    person_id="p1",
    person_name="Joe Kast",
    post_id="post-1",
    post_label="Sheriff",
    organization_id="o1",
    organization_name="County Officers",
    jurisdiction_ocdid=_OCDID,
    role_label="Sheriff",
    label=None,
    start_date="2021-01",
    end_date=None,
    opened_on=date(2023, 2, 14),
    closed_on=date(2025, 1, 7),
    source_labels=["Sheriff"],
    source_urls=["https://co.marion.or.us/sheriff"],
)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(memberships_router.get_router(), prefix="/memberships")
    return TestClient(app)


@pytest.mark.unit
def test_history_is_its_own_route_not_a_jurisdiction_named_history(client):
    with patch(
        "routers.api.memberships.membership_history.get_for_jurisdiction",
        new_callable=AsyncMock,
        return_value=[],
    ) as get_for_jurisdiction, patch(
        "routers.api.memberships.memberships.list_by_person", new_callable=AsyncMock
    ) as list_by_person:
        response = client.get(f"/memberships/history/{_OCDID}")

    assert response.status_code == 200
    assert response.json() == {"data": {"memberships": []}}
    get_for_jurisdiction.assert_awaited_once_with(_OCDID)
    list_by_person.assert_not_awaited()


@pytest.mark.unit
def test_history_sends_days_as_iso_strings(client):
    with patch(
        "routers.api.memberships.membership_history.get_for_jurisdiction",
        new_callable=AsyncMock,
        return_value=[_PERIOD],
    ):
        response = client.get(f"/memberships/history/{_OCDID}")

    [period] = response.json()["data"]["memberships"]
    assert (period["opened_on"], period["closed_on"]) == ("2023-02-14", "2025-01-07")
    assert period["start_date"] == "2021-01"
