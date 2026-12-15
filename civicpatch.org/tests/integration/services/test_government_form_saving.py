"""Saving a jurisdiction's government form with who set it: a person replaces any, a run any but a
person's, and either builds the organizations it implies. Also whether a run is asked for it at all."""

import json

import pytest
import pytest_asyncio

from database.database import get_pool
from database.organizations import ensure_defaults_exist
from database.users import SYSTEM_USER_ID
from services.government_form import (
    GovernmentFormNotAtLevel,
    SetByPerson,
    government_form_choices,
    set_government_form,
)
from database.government_forms import get_government_form_source, get_resolved_government
from shared.schemas import GovernmentForm, PersonFormSource, QuoteScope, RunFormSource, Source, SourceExtras
from shared.utils.government_forms import DerivedOrganization
from shared.utils.layered_config import ConfigFile, ConfigRole, GovernmentFormConfig

_CITY = "ocd-jurisdiction/country:us/state:wa/place:zysave_city/government"
_PERSON = PersonFormSource(user_id=SYSTEM_USER_ID)
_QUOTE = Source(
    url="https://zysave.gov/charter", note="The mayor shall be elected by the voters",
    extras=SourceExtras(law_version_id="5d3e2c6a-0c4b-4b8e-9a2d-1f6e7c8b9a01", matched_in=QuoteScope.SENTENCE),
)
_RUN = RunFormSource(pipeline_run_id="run-1", quote=_QUOTE)

_CONFIGS = {
    "data_source/local/config.yml": ConfigFile(
        roles=[ConfigRole(id="mayor", label="Mayor"), ConfigRole(id="council-member", label="Council Member")],
        government_forms={
            GovernmentForm.MAYOR_COUNCIL: GovernmentFormConfig(
                organizations=[
                    DerivedOrganization(name="Council", role_labels=["Council Member"]),
                    DerivedOrganization(name="Office of the Mayor", role_labels=["Mayor"]),
                ]
            ),
            GovernmentForm.COUNCIL_MANAGER: GovernmentFormConfig(
                organizations=[DerivedOrganization(name="Council", role_labels=["Council Member", "Mayor"])]
            ),
        }
    ),
}


@pytest_asyncio.fixture(autouse=True)
async def _seeded():
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for path, config in _CONFIGS.items():
            await cur.execute(
                """
                INSERT INTO jurisdiction_configs (path, content, commit_sha) VALUES (%s, %s, 'test')
                ON CONFLICT (path) DO UPDATE SET content = EXCLUDED.content
                """,
                (path, config.model_dump_json()),
            )
        await cur.execute(
            "INSERT INTO jurisdictions (jurisdiction_ocdid, state, data, updated_at) VALUES (%s, 'wa', %s, now())",
            (_CITY, json.dumps({"name": "Zysave city"})),
        )
        await conn.commit()
    await ensure_defaults_exist([_CITY])
    yield
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("DELETE FROM activity WHERE jurisdiction_ocdid = %s", (_CITY,))
        await cur.execute("DELETE FROM organizations WHERE jurisdiction_ocdid = %s", (_CITY,))
        await cur.execute("DELETE FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_CITY,))
        await cur.execute("DELETE FROM jurisdiction_configs WHERE path = ANY(%s)", (list(_CONFIGS),))
        await conn.commit()


async def _organization_names() -> list[str]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT name FROM organizations WHERE jurisdiction_ocdid = %s ORDER BY meta_is_default DESC, name",
            (_CITY,),
        )
        return [row[0] for row in await cur.fetchall()]


async def _logged_fields() -> list[dict]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT changes->'fields' FROM activity WHERE jurisdiction_ocdid = %s ORDER BY created_at",
            (_CITY,),
        )
        return [row[0] for row in await cur.fetchall()]


async def _saved_form() -> GovernmentForm | None:
    return (await get_resolved_government(_CITY)).government_form


async def _saved_source() -> dict | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute("SELECT extras_government_form_source FROM jurisdictions WHERE jurisdiction_ocdid = %s", (_CITY,))
        row = await cur.fetchone()
    assert row is not None
    return row[0]


async def _by_person(government_form: GovernmentForm) -> None:
    await set_government_form(_CITY, government_form, _PERSON, SYSTEM_USER_ID)


async def _by_run(government_form: GovernmentForm) -> None:
    await set_government_form(_CITY, government_form, _RUN, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_setting_the_form_saves_it_and_who_set_it_logs_it_and_builds_its_organizations():
    await _by_person(GovernmentForm.MAYOR_COUNCIL)

    assert await _saved_form() == GovernmentForm.MAYOR_COUNCIL
    assert await _saved_source() == {"user_id": SYSTEM_USER_ID}
    assert await _organization_names() == ["City Officers", "Council", "Office of the Mayor"]
    assert [{"field": "government_form", "before": None, "after": "mayor_council", "sources": []}] in (
        await _logged_fields()
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_saved_forms_source_reads_back_as_the_run_or_person_that_set_it():
    assert await get_government_form_source(_CITY) is None

    await _by_run(GovernmentForm.MAYOR_COUNCIL)
    assert await get_government_form_source(_CITY) == _RUN

    await _by_person(GovernmentForm.MAYOR_COUNCIL)
    assert await get_government_form_source(_CITY) == _PERSON


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_person_overwrites_a_saved_form():
    await _by_person(GovernmentForm.COUNCIL_MANAGER)

    await _by_person(GovernmentForm.MAYOR_COUNCIL)

    assert await _saved_form() == GovernmentForm.MAYOR_COUNCIL


@pytest.mark.integration
@pytest.mark.asyncio
async def test_changing_the_form_adds_its_organizations_and_removes_none():
    await _by_person(GovernmentForm.MAYOR_COUNCIL)

    await _by_person(GovernmentForm.COUNCIL_MANAGER)

    assert await _organization_names() == ["City Officers", "Council", "Office of the Mayor"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_runs_form_is_saved_with_its_run_and_its_quote_logged():
    await _by_run(GovernmentForm.MAYOR_COUNCIL)

    assert await _saved_form() == GovernmentForm.MAYOR_COUNCIL
    assert await _saved_source() == _RUN.model_dump(mode="json")
    assert [{"field": "government_form", "before": None, "after": "mayor_council", "sources": [_QUOTE.model_dump(mode="json")]}] in (
        await _logged_fields()
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_later_run_replaces_a_runs_form():
    await _by_run(GovernmentForm.COUNCIL_MANAGER)

    await _by_run(GovernmentForm.MAYOR_COUNCIL)

    assert await _saved_form() == GovernmentForm.MAYOR_COUNCIL


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_run_never_replaces_a_persons_form_and_logs_nothing():
    await _by_person(GovernmentForm.COUNCIL_MANAGER)

    with pytest.raises(SetByPerson):
        await _by_run(GovernmentForm.MAYOR_COUNCIL)

    assert await _saved_form() == GovernmentForm.COUNCIL_MANAGER
    assert await _saved_source() == {"user_id": SYSTEM_USER_ID}
    assert len(await _logged_fields()) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_person_replaces_a_runs_form():
    await _by_run(GovernmentForm.MAYOR_COUNCIL)

    await _by_person(GovernmentForm.COUNCIL_MANAGER)

    assert (await _saved_form(), await _saved_source()) == (GovernmentForm.COUNCIL_MANAGER, {"user_id": SYSTEM_USER_ID})


@pytest.mark.integration
@pytest.mark.asyncio
async def test_an_undecided_jurisdiction_is_offered_every_allowed_form():
    assert await government_form_choices(_CITY) == [GovernmentForm.MAYOR_COUNCIL, GovernmentForm.COUNCIL_MANAGER]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_no_choices_once_the_form_is_set():
    await _by_person(GovernmentForm.MAYOR_COUNCIL)

    assert await government_form_choices(_CITY) == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_form_from_another_level_is_refused():
    with pytest.raises(GovernmentFormNotAtLevel):
        await _by_person(GovernmentForm.COUNTY_EXECUTIVE)

    assert await _saved_form() is None
