"""CHOOSE_FORM: the law is asked which offered form it gives the place, and the form is saved only with a
quote naming one of its bodies or offices. Whether to ask is cp.org's call."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import requests

from runners.pipeline02_organizations_collector.government_form import answered_government_form, form_names, form_source
from runners.pipeline02_organizations_collector.schemas import (
    GovernmentFormAnswer,
    OrganizationsCollectorConfig,
    OrganizationsCollectorContext,
    OrganizationsCollectorData,
    OrganizationsCollectorStep,
)
from runners.pipeline02_organizations_collector.sections import GoverningLawPage
from runners.pipeline02_organizations_collector.transitions.main import choose_form, find_rules, select_sections
from services.open_router.governing_law_prompts import GOVERNMENT_FORM_NOT_SETTLED
from shared.schemas import GovernmentForm, JurisdictionExtras, LawKind, LawVersion, RunFormSource
from shared.utils.government_forms import DerivedOrganization
from shared.utils.layered_config import ConfigFile, ConfigRole, GovernmentFormConfig, merged_config
from shared.utils.statuses import PipelineRunStatus

pytestmark = pytest.mark.unit

_TWO = [GovernmentForm.MAYOR_COUNCIL, GovernmentForm.OPEN_TOWN_MEETING]
_CONFIG = merged_config(
    ConfigFile(
        roles=[
            ConfigRole(id="member", label="Member", aliases=["Council Member", "Select Board Member"]),
            ConfigRole(id="mayor", label="Mayor"),
        ],
        government_forms={
            GovernmentForm.MAYOR_COUNCIL: GovernmentFormConfig(
                organizations=[DerivedOrganization(name="Council", role_labels=["Council Member", "Mayor"])]
            ),
            GovernmentForm.OPEN_TOWN_MEETING: GovernmentFormConfig(
                organizations=[DerivedOrganization(name="Select Board", role_labels=["Select Board Member"])]
            ),
        },
    ),
    None,
)
_CHARTER = GoverningLawPage(
    id="version-1",
    source_url="https://wayne.gov/charter",
    kind=LawKind.CHARTER,
    text="Section 1. The town shall be governed by a Select Board of five members elected at town meeting.",
    form_of_government=None,
)
_VERSION = LawVersion(
    id="version-1",
    law_id="law-1",
    kind=LawKind.CHARTER,
    source_url=_CHARTER.source_url,
    text_blob_id="blob-1",
    file_blob_id=None,
    first_seen_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
    last_checked_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
    pipeline_run_id="run-0",
    uploaded_by_user_id=None,
    form_of_government=None,
)
_API = "services.civicpatch_api"
_LLM = "services.open_router.llm.run_prompt"


def _answer(government_form: str, quote: str = "") -> GovernmentFormAnswer:
    return GovernmentFormAnswer(government_form=government_form, quote=quote)


def test_an_answer_counts_only_if_it_was_offered():
    assert answered_government_form(_answer("open_town_meeting"), _TWO) == GovernmentForm.OPEN_TOWN_MEETING
    assert answered_government_form(_answer("council_manager"), _TWO) is None
    assert answered_government_form(_answer(GOVERNMENT_FORM_NOT_SETTLED), _TWO) is None


def test_a_forms_names_are_its_bodies_and_its_offices_as_it_labels_them():
    assert form_names(_CONFIG, "Wayne town", GovernmentForm.MAYOR_COUNCIL) == ["Council", "Council Member", "Mayor"]


def test_a_quote_is_widened_on_the_page_holding_it_and_cites_that_version():
    source = form_source("governed by a Select Board", [_CHARTER], ["Select Board"])

    assert source is not None
    assert (source.url, source.extras.law_version_id) == (_CHARTER.source_url, "version-1")
    assert "Select Board of five members" in source.note


def test_a_quote_naming_none_of_the_forms_bodies_or_offices_is_no_source():
    assert form_source("governed by a Select Board", [_CHARTER], ["Council", "Mayor"]) is None


def _context(choices: list[GovernmentForm], selected: str | None = None) -> OrganizationsCollectorContext:
    return OrganizationsCollectorContext(
        pipeline_run_id="run-1",
        current_state=PipelineRunStatus.INIT,
        data=OrganizationsCollectorData(
            jurisdiction_ocdid="ocd-jurisdiction/country:us/state:me/place:wayne/government",
            config=OrganizationsCollectorConfig(
                name="Wayne town",
                law_versions=[_VERSION],
                jurisdiction_config=_CONFIG,
                government_form=None,
                government_form_choices=choices,
            ),
            governing_law_pages=[_CHARTER],
            selected_governing_law_text=selected,
        ),
    )


async def _choose(answer: dict | Exception, save: AsyncMock | None = None):
    save = save or AsyncMock()
    model = AsyncMock(side_effect=answer) if isinstance(answer, Exception) else AsyncMock(return_value=answer)
    with (
        patch(_LLM, new=model) as ask,
        patch(f"{_API}.patch_jurisdiction_extras", new=save),
        patch(f"{_API}.get_extras_organizations_by_input_hash", new=AsyncMock(return_value=None)),
    ):
        next_context, next_state = await choose_form(MagicMock(), MagicMock(), _context(_TWO, "# Charter\n\n" + _CHARTER.text), AsyncMock())
    assert next_state == OrganizationsCollectorStep.EXTRACT
    return next_context, ask, save


@pytest.mark.asyncio
async def test_a_quoted_form_is_saved_with_its_run_and_quote_and_its_roles_are_asked():
    next_context, ask, save = await _choose({"government_form": "open_town_meeting", "quote": "governed by a Select Board"})

    assert next_context.data.config.government_form == GovernmentForm.OPEN_TOWN_MEETING
    sent: JurisdictionExtras = save.await_args.args[2]
    assert sent.extras_government_form == GovernmentForm.OPEN_TOWN_MEETING
    assert isinstance(sent.extras_government_form_source, RunFormSource)
    assert sent.extras_government_form_source.pipeline_run_id == "run-1"
    assert sent.extras_government_form_source.quote.extras.law_version_id == "version-1"
    assert [ask.role_id for ask in next_context.data.pending_asks] == ["member"]
    question = ask.await_args.kwargs["content"]
    assert question.startswith("# Charter") and "open_town_meeting" in question and "council_manager" not in question


@pytest.mark.asyncio
async def test_a_law_that_settles_no_offered_form_saves_nothing_and_asks_every_forms_roles():
    next_context, _, save = await _choose({"government_form": GOVERNMENT_FORM_NOT_SETTLED, "quote": ""})

    save.assert_not_awaited()
    assert next_context.data.config.government_form is None
    assert {ask.role_id for ask in next_context.data.pending_asks} == {"member", "mayor"}


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [requests.ConnectionError("down"), requests.HTTPError("502"), ValueError("not json")])
async def test_a_question_openrouter_cannot_answer_saves_nothing_and_asks_every_forms_roles(failure: Exception):
    next_context, _, save = await _choose(failure)

    save.assert_not_awaited()
    assert {ask.role_id for ask in next_context.data.pending_asks} == {"member", "mayor"}


@pytest.mark.asyncio
async def test_a_form_whose_quote_names_none_of_its_offices_is_not_saved():
    next_context, _, save = await _choose({"government_form": "mayor_council", "quote": "governed by a Select Board"})

    save.assert_not_awaited()
    assert next_context.data.config.government_form is None


@pytest.mark.asyncio
async def test_a_form_cp_org_refuses_leaves_every_form():
    refused = httpx.HTTPStatusError("409", request=MagicMock(), response=MagicMock())
    next_context, _, save = await _choose(
        {"government_form": "open_town_meeting", "quote": "governed by a Select Board"}, AsyncMock(side_effect=refused)
    )

    save.assert_awaited_once()
    assert next_context.data.config.government_form is None


async def _select_and_find(choices: list[GovernmentForm]):
    named = {"action": "done", "ids": ["P01"], "words": ""}
    limits = MagicMock(pipeline_run_cap_usd=1)
    with (
        patch(f"{_API}.get_law_version", new=AsyncMock(return_value=_CHARTER.model_dump())),
        patch(f"{_API}.get_extras_organizations_by_input_hash", new=AsyncMock(return_value=None)),
        patch(_LLM, new=AsyncMock(return_value=named)) as ask,
    ):
        selected, after_select = await select_sections(limits, MagicMock(), _context(choices), AsyncMock())
        found, after_find = await find_rules(limits, MagicMock(), selected, AsyncMock())
    return selected, after_select, found, after_find, ask


@pytest.mark.asyncio
async def test_with_choices_the_rules_are_found_and_the_form_asked_before_any_role():
    selected, after_select, found, after_find, _ = await _select_and_find(_TWO)

    assert after_select == OrganizationsCollectorStep.FIND_RULES
    assert selected.data.pending_asks == []
    assert after_find == OrganizationsCollectorStep.CHOOSE_FORM
    assert found.data.selected_governing_law_text == "# Charter\n\n" + _CHARTER.text
    assert found.data.pending_asks == []


@pytest.mark.asyncio
async def test_with_no_choices_the_form_is_never_asked():
    _, after_select, _, after_find, ask = await _select_and_find([])

    assert after_select == OrganizationsCollectorStep.FIND_RULES
    assert after_find == OrganizationsCollectorStep.EXTRACT
    assert [call.kwargs["prompt_name"] for call in ask.await_args_list] == ["find_rules"]
