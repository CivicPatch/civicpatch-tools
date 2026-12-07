"""PersonOrganizationPlacement of one scraped person: the rules settle what they can; Jev, then the model, the rest."""

from unittest.mock import AsyncMock, patch

import pytest

import services.open_router.prompts as open_router_prompts
from runners.pipeline03_people_collector.constants import MATCH_MAX_OUTPUT_TOKENS
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.organization_match import (
    match_response_schema,
    place_words,
    with_role_aliases,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.person_placement import (
    PageHeadings,
    PersonOrganizationPlacement,
    RulesPersonOrganizationPlacement,
    page_headings,
    placed_by_rules,
    person_organization_placements,
)
from services.open_router.decisions import ChoiceAnswer
from shared.schemas import KnownOrganization, Role, RoleConfig, SelectionMethod
from shared.utils.statuses import OrganizationPlacedBy
from shared.utils.taxonomy import build_taxonomy

pytestmark = pytest.mark.unit

_MODULE = "runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.person_placement"
_TAXONOMY = build_taxonomy(
    RoleConfig(
        roles=[
            Role(id="member", label="Member", aliases=["Select Board Member"]),
            Role(id="chair", label="Chair", selection_method=SelectionMethod.ELECTED_BY_MEMBERS),
            Role(id="vice-chair", label="Vice Chair", selection_method=SelectionMethod.ELECTED_BY_MEMBERS),
            Role(id="clerk", label="Clerk", aliases=["Town Clerk", "Village Clerk"]),
            Role(id="treasurer", label="Treasurer", aliases=["Town Treasurer", "Village Treasurer"]),
            Role(id="moderator", label="Moderator"),
            Role(id="mayor", label="Mayor"),
            Role(id="lister", label="Lister"),
            Role(id="road-commissioner", label="Road Commissioner"),
            Role(id="library-trustee", label="Library Trustee"),
            Role(id="trustee", label="Trustee"),
        ]
    )
)
_SELECTBOARD = KnownOrganization(id="sb", name="Selectboard", role_labels=["Select Board Member", "Chair", "Vice Chair"])
_TOWN_MEETING = KnownOrganization(id="tm", name="Town Meeting", role_labels=["Moderator"])
_TOWN_OFFICERS = KnownOrganization(id="to", name="Town Officers", role_labels=["Town Clerk", "Town Treasurer"], meta_is_default=True)
_TRUSTEES = KnownOrganization(id="bt", name="Board of Trustees", role_labels=["Trustee"])
_VILLAGE_OFFICERS = KnownOrganization(id="vo", name="Village Officers", role_labels=["Village Clerk", "Village Treasurer"], meta_is_default=True)
_COUNCIL = KnownOrganization(id="c", name="Council", role_labels=["Council Member"])
_MAYOR = KnownOrganization(id="m", name="Office of the Mayor", role_labels=["Mayor"])
_LISTERS = KnownOrganization(id="bl", name="Board of Listers", role_labels=["Lister"])
_TOWN = [_SELECTBOARD, _TOWN_MEETING, _TOWN_OFFICERS]
_NO_HEADINGS = PageHeadings()


def _rules(organization_label, label, organizations=_TOWN, place_name="Georgia town") -> RulesPersonOrganizationPlacement:
    place = place_words(with_role_aliases(organizations, _TAXONOMY), _TAXONOMY, place_name)
    return placed_by_rules(organization_label, label, place, _TAXONOMY)


def test_a_page_s_title_and_first_heading_are_read_and_missing_ones_are_none():
    html = "<html><head><title> Selectboard | Hinesburg, VT </title></head><body><h1>Selectboard</h1><h1>Other</h1></body></html>"

    assert page_headings(html) == PageHeadings(title="Selectboard | Hinesburg, VT", first_heading="Selectboard")
    assert page_headings("<p>no headings</p>") == PageHeadings()


def test_a_member_of_a_board_the_town_does_not_have_is_left_to_the_models_not_put_on_the_selectboard():
    assert _rules("Library Board of Trustees", "Library Trustee Chair") == RulesPersonOrganizationPlacement(settled=False)


def test_a_bare_member_under_a_heading_naming_no_body_is_left_to_the_models():
    assert _rules("Library Board of Trustees", "Member") == RulesPersonOrganizationPlacement(settled=False)


def test_an_officer_listed_under_a_board_s_heading_goes_to_the_default():
    village = [_TRUSTEES, _VILLAGE_OFFICERS]

    assert _rules("Board of Trustees", "Treasurer", village, place_name="Barton village") == RulesPersonOrganizationPlacement(
        settled=True, organization_name="Village Officers", placed_by=OrganizationPlacedBy.ROLE
    )


def test_a_chair_beside_a_post_role_no_board_holds_is_left_to_the_models():
    assert _rules("Selectboard", "Chair and Road Commissioner") == RulesPersonOrganizationPlacement(settled=False)


def test_a_board_member_beside_a_post_role_no_board_holds_is_left_to_the_models():
    assert _rules("Town Officials", "Select Board Clerk, Justice of the Peace") == RulesPersonOrganizationPlacement(settled=False)


def test_a_plantation_selectman_who_is_also_an_overseer_is_left_to_the_models_not_put_in_the_default():
    taxonomy = build_taxonomy(
        RoleConfig(
            roles=[
                Role(id="member", label="Member", aliases=["Selectman", "Select Board Member"]),
                Role(id="assessor", label="Assessor"),
                Role(id="chair", label="Chair", selection_method=SelectionMethod.ELECTED_BY_MEMBERS),
            ]
        )
    )
    board = KnownOrganization(id="sb", name="Select Board", role_labels=["Select Board Member", "Assessor", "Chair"])
    officers = KnownOrganization(id="po", name="Plantation Officers", role_labels=[], meta_is_default=True)
    place = place_words(with_role_aliases([board, officers], taxonomy), taxonomy, "Baring plantation")

    assert placed_by_rules("Plantation Board", "Selectman, Assessor, Overseer of the Poor", place, taxonomy) == RulesPersonOrganizationPlacement(settled=False)


def test_a_role_one_listed_body_holds_places_there_whatever_the_heading_says():
    assert _rules(None, "Town Moderator") == RulesPersonOrganizationPlacement(settled=True, organization_name="Town Meeting", placed_by=OrganizationPlacedBy.ROLE)
    assert _rules("Mayor & City Council", "Mayor", [_COUNCIL, _MAYOR], place_name="Greenwood Village city").organization_name == "Office of the Mayor"
    assert _rules("Contact Us", "Lister", [_LISTERS, _TOWN_OFFICERS], place_name="Athens town").organization_name == "Board of Listers"


def test_a_seat_on_a_board_beside_an_officer_role_places_on_the_board():
    assert _rules(None, "Select Board Member and Road Commissioner").organization_name == "Selectboard"


def test_a_deputy_of_a_role_a_board_holds_is_left_to_the_models_not_put_on_the_board():
    board = KnownOrganization(id="b", name="Board", role_labels=["Clerk", "Treasurer", "Trustee"])

    assert _rules("Board", "Deputy Treasurer", [board], place_name="Leighton township") == RulesPersonOrganizationPlacement(settled=False)


def test_a_bare_position_with_no_organization_label_is_left_to_the_models_whatever_the_page_is_called():
    assert _rules(None, "Vice Chair", place_name="Hinesburg town") == RulesPersonOrganizationPlacement(settled=False)


@pytest.mark.asyncio
async def test_what_the_rules_settle_asks_no_model():
    with patch(f"{_MODULE}.decisions.choose", new=AsyncMock()) as choose, patch(f"{_MODULE}.open_router_llm.run_prompt", new=AsyncMock()) as run_prompt:
        names = await person_organization_placements([(None, "Town Moderator")], _TOWN, _TAXONOMY, _NO_HEADINGS, "run", "ocd-jurisdiction/country:us/state:vt/place:georgia/government", "Georgia town", "https://x.gov")

    assert names == [PersonOrganizationPlacement(organization_name="Town Meeting", placed_by=OrganizationPlacedBy.ROLE)]
    choose.assert_not_awaited()
    run_prompt.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_sure_jev_decides_once_per_distinct_person_and_the_model_is_not_asked():
    choose = AsyncMock(return_value=ChoiceAnswer(choice="Selectboard", confidence=0.9))
    people = [("Board", "Member"), ("Board", "Member")]

    with patch(f"{_MODULE}.decisions.choose", new=choose), patch(f"{_MODULE}.open_router_llm.run_prompt", new=AsyncMock()) as run_prompt:
        names = await person_organization_placements(people, _TOWN, _TAXONOMY, _NO_HEADINGS, "run", "ocd-jurisdiction/country:us/state:vt/place:georgia/government", "Georgia town", "https://x.gov")

    assert names == [PersonOrganizationPlacement(organization_name="Selectboard", placed_by=OrganizationPlacedBy.JEV)] * 2
    assert choose.await_count == 1
    run_prompt.assert_not_awaited()


@pytest.mark.asyncio
async def test_an_unsure_jev_hands_the_person_to_the_capped_model_whose_none_is_no_organization():
    choose = AsyncMock(return_value=ChoiceAnswer(choice="Selectboard", confidence=0.3))
    run_prompt = AsyncMock(return_value=match_response_schema(["Selectboard", "Town Meeting"]).model_validate({"organization": "none"}))

    with patch(f"{_MODULE}.decisions.choose", new=choose), patch(f"{_MODULE}.open_router_llm.run_prompt", new=run_prompt):
        names = await person_organization_placements([("Board", "Member")], _TOWN, _TAXONOMY, _NO_HEADINGS, "run", "ocd-jurisdiction/country:us/state:vt/place:georgia/government", "Georgia town", "https://x.gov")

    assert names == [PersonOrganizationPlacement(organization_name=None, placed_by=OrganizationPlacedBy.LLM)]
    assert run_prompt.await_args is not None
    assert run_prompt.await_args.kwargs["max_output_tokens"] == MATCH_MAX_OUTPUT_TOKENS


def test_the_question_names_the_place_the_page_both_labels_and_every_choice():
    question = open_router_prompts.person_organization_question(
        "Georgia town", "Library | Georgia", "Library Trustees", "Library Board of Trustees", "Member", [_SELECTBOARD, _TOWN_MEETING]
    )
    criteria = open_router_prompts.person_organization_criteria([_SELECTBOARD, _TOWN_MEETING])

    for text in ["Georgia town", '"Library | Georgia"', '"Library Trustees"', '"Library Board of Trustees"', '"Member"', '"Selectboard"', '"none"']:
        assert text in question
    assert set(criteria) == {"Selectboard", "Town Meeting", "none"}
    assert "a fund, a library, a building" in open_router_prompts.person_organization_prompt()


def test_each_body_is_offered_with_its_seats_so_another_board_s_member_is_not_its_member():
    board = KnownOrganization(id="b", name="Board", role_labels=["Supervisor", "Clerk", "Treasurer", "Trustee"])

    question = open_router_prompts.person_organization_question(
        "Leighton township", None, None, "Zoning Board of Appeals", "Zoning Board of Appeals Member", [board]
    )
    criteria = open_router_prompts.person_organization_criteria([board])

    assert '- "Board" (Supervisor, Clerk, Treasurer, Trustee)' in question
    assert "the Board (Supervisor, Clerk, Treasurer, Trustee) as a member" in criteria["Board"]


def test_the_heading_s_words_placing_a_person_say_so():
    assert _rules("Selectboard", "Chair").placed_by == OrganizationPlacedBy.HEADING
