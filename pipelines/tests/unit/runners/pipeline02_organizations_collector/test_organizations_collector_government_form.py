"""What pipeline 2 reads back from the model's form answer, and INIT asking it first. Whether to ask is cp.org's call."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from runners.pipeline02_organizations_collector.government_form import (
    answered_body,
    answered_government_form,
    asks_body,
    forms_by_body,
)
from runners.pipeline02_organizations_collector.schemas import (
    OrganizationsCollectorConfig,
    OrganizationsCollectorContext,
    OrganizationsCollectorData,
    OrganizationsCollectorStep,
)
from runners.pipeline02_organizations_collector.transitions.main import start
from shared.schemas import GovernmentForm
from shared.utils.government_forms import DerivedOrganization
from shared.utils.layered_config import ConfigFile, ConfigRole, GovernmentFormConfig, MergedConfig, merged_config
from shared.utils.statuses import PipelineRunStatus

pytestmark = pytest.mark.unit

_TWO = [GovernmentForm.MAYOR_COUNCIL, GovernmentForm.COUNCIL_MANAGER]


def test_an_answer_counts_only_if_it_was_offered():
    assert answered_government_form({"government_form": "council_manager"}, _TWO) == GovernmentForm.COUNCIL_MANAGER
    assert answered_government_form({"government_form": "open_town_meeting"}, _TWO) is None
    assert answered_government_form({}, _TWO) is None


_TOWN_FORMS = [GovernmentForm.COUNCIL_MANAGER, GovernmentForm.OPEN_TOWN_MEETING]
_GOVERNMENT_FORM = "runners.pipeline02_organizations_collector.government_form"


def _context(choices: list[GovernmentForm], config: MergedConfig | None = None) -> OrganizationsCollectorContext:
    return OrganizationsCollectorContext(
        pipeline_run_id="run-1",
        current_state=PipelineRunStatus.INIT,
        data=OrganizationsCollectorData(
            jurisdiction_ocdid="ocd-jurisdiction/country:us/state:me/place:wayne/government",
            config=OrganizationsCollectorConfig(
                name="Wayne town",
                governing_law=None,
                jurisdiction_config=config or merged_config(ConfigFile(), ConfigFile()),
                government_form=None,
                government_form_choices=choices,
            ),
        ),
    )


async def _start(choices: list[GovernmentForm], answer: dict | None):
    with (
        patch(f"{_GOVERNMENT_FORM}.google_gemini_llm.run_prompt", new=AsyncMock(return_value=answer)) as ask,
        patch(f"{_GOVERNMENT_FORM}.civicpatch_api.patch_jurisdiction_extras", new=AsyncMock()) as save,
    ):
        next_context, next_state = await start(MagicMock(), MagicMock(), _context(choices), AsyncMock())
    assert next_state == OrganizationsCollectorStep.SELECT_SECTIONS
    return next_context, ask, save


@pytest.mark.asyncio
async def test_init_asks_the_form_and_runs_with_the_one_it_saved():
    next_context, _, save = await _start(_TOWN_FORMS, {"government_form": "open_town_meeting"})

    assert next_context.data.config.government_form == GovernmentForm.OPEN_TOWN_MEETING
    save.assert_awaited_once()


@pytest.mark.asyncio
async def test_init_with_no_choices_asks_nothing():
    next_context, ask, _ = await _start([], None)

    ask.assert_not_awaited()
    assert next_context.data.config.government_form is None


@pytest.mark.asyncio
async def test_an_answer_naming_no_offered_form_leaves_every_form_and_saves_nothing():
    next_context, _, save = await _start(_TOWN_FORMS, {"government_form": "commission"})

    save.assert_not_awaited()
    assert next_context.data.config.government_form is None


_COUNCIL = [DerivedOrganization(name="Council", role_labels=["Council Member"])]
_BODIES_CONFIG = merged_config(
    ConfigFile(
        roles=[ConfigRole(id="member", label="Member", aliases=["Council Member", "Select Board Member"])],
        government_forms={
            GovernmentForm.MAYOR_COUNCIL: GovernmentFormConfig(organizations=_COUNCIL),
            GovernmentForm.COUNCIL_MANAGER: GovernmentFormConfig(organizations=_COUNCIL),
            GovernmentForm.OPEN_TOWN_MEETING: GovernmentFormConfig(
                organizations=[DerivedOrganization(name="Select Board", role_labels=["Select Board Member"])]
            ),
        },
    ),
    None,
)
_THREE = [GovernmentForm.MAYOR_COUNCIL, GovernmentForm.COUNCIL_MANAGER, GovernmentForm.OPEN_TOWN_MEETING]


def test_forms_are_grouped_by_their_governing_body():
    assert forms_by_body(_BODIES_CONFIG, "Wayne town", _THREE) == {
        "Council": [GovernmentForm.MAYOR_COUNCIL, GovernmentForm.COUNCIL_MANAGER],
        "Select Board": [GovernmentForm.OPEN_TOWN_MEETING],
    }


def test_the_body_is_asked_only_when_it_tells_choices_apart_and_every_choice_has_one():
    assert asks_body(forms_by_body(_BODIES_CONFIG, "Wayne town", _THREE), _THREE)
    assert not asks_body(forms_by_body(_BODIES_CONFIG, "Wayne town", _TWO), _TWO)
    with_no_body = [*_THREE, GovernmentForm.COMMISSION]
    assert not asks_body(forms_by_body(_BODIES_CONFIG, "Wayne town", with_no_body), with_no_body)


def test_a_body_counts_only_if_it_was_offered():
    bodies = forms_by_body(_BODIES_CONFIG, "Wayne town", _THREE)
    assert answered_body({"body": "Select Board"}, bodies) == "Select Board"
    assert answered_body({"body": "none"}, bodies) is None
    assert answered_body({"body": "Town Council"}, bodies) is None


async def _start_with_bodies(answers: list[dict]):
    with (
        patch(f"{_GOVERNMENT_FORM}.google_gemini_llm.run_prompt", new=AsyncMock(side_effect=answers)) as ask,
        patch(f"{_GOVERNMENT_FORM}.civicpatch_api.patch_jurisdiction_extras", new=AsyncMock()) as save,
    ):
        next_context, _ = await start(MagicMock(), MagicMock(), _context(_THREE, _BODIES_CONFIG), AsyncMock())
    return next_context, ask, save


@pytest.mark.asyncio
async def test_a_body_with_one_form_settles_it_without_asking_the_form():
    next_context, ask, save = await _start_with_bodies([{"body": "Select Board", "url": "", "quote": ""}])

    assert next_context.data.config.government_form == GovernmentForm.OPEN_TOWN_MEETING
    assert ask.await_count == 1
    save.assert_awaited_once()


@pytest.mark.asyncio
async def test_a_body_two_forms_share_asks_the_form_between_those_two():
    next_context, ask, _ = await _start_with_bodies([{"body": "Council"}, {"government_form": "council_manager"}])

    assert next_context.data.config.government_form == GovernmentForm.COUNCIL_MANAGER
    form_prompt = ask.await_args_list[1].args[2]
    assert "council_manager" in form_prompt and "open_town_meeting" not in form_prompt


@pytest.mark.asyncio
async def test_no_body_named_asks_the_form_among_every_choice():
    next_context, ask, _ = await _start_with_bodies([{"body": "none"}, {"government_form": "open_town_meeting"}])

    assert next_context.data.config.government_form == GovernmentForm.OPEN_TOWN_MEETING
    assert "mayor_council" in ask.await_args_list[1].args[2]
