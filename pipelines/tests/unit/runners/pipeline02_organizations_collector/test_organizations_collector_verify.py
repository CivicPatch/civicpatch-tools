"""VERIFY's decision per role, over a small charter and the general law cached beside it."""

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from runners.pipeline02_organizations_collector.role_asks import RoleAsk
from runners.pipeline02_organizations_collector.schemas import (
    FilledBy,
    OrganizationsCollectorConfig,
    OrganizationsCollectorContext,
    OrganizationsCollectorData,
    OrganizationsCollectorStep,
    RoleAnswer,
    RoleClaim,
)
from runners.pipeline02_organizations_collector.sections import GoverningLawPage
from runners.pipeline02_organizations_collector.transitions.main import verify
from runners.pipeline02_organizations_collector.verify import MAX_ROUNDS, citation, rejected_quotes, role_outcomes, role_summaries, unquoted_charter_urls
from shared.schemas import FoundBy, GoverningLaw, GoverningLawKind, LawKind, QuoteScope, SelectionMethod
from shared.utils.layered_config import Classification, ConfigFile, GovernedBy, GoverningLawConfig, merged_config

pytestmark = pytest.mark.unit

_STATUTE_URL = "https://legislature.vermont.gov/statutes/section/24/033/00871"
_VERMONT = GoverningLawConfig(
    charter_terms=["charter"],
    classifications={"town": Classification(governed_by=GovernedBy.CHARTER_OR_GENERAL_LAW)},
)
_CITY = GoverningLawConfig(
    charter_terms=["charter"],
    classifications={"town": Classification(governed_by=GovernedBy.CHARTER)},
)
_CHARTER = GoverningLawPage(
    id="charter",
    source_url="https://legislature.vermont.gov/statutes/fullchapter/24APPENDIX/153",
    kind=LawKind.CHARTER,
    text="- **§ 401. Officers**\nThe Selectboard shall appoint a Town Clerk. The Selectboard shall consist of five members elected at large.\n",
)
_STATUTE = GoverningLawPage(
    id="statute",
    source_url=_STATUTE_URL,
    kind=LawKind.STATUTE,
    text="- **§ 871. Town officers**\nThe town clerk shall be elected at the annual meeting.\n",
)
_LAW = GoverningLaw(
    kind=GoverningLawKind.CHARTER,
    classification="town",
    found_by=FoundBy.STATE_INDEX,
    law_version_ids=["charter", "statute"],
    collected_at=datetime(2026, 10, 20, tzinfo=timezone.utc),
    cost_usd=None,
)
_MEMBER = RoleAsk(organization_name="Select Board", role_id="member", role_label="Select Board Member", names=["Select Board Member", "selectboard member", "members"])
_CLERK = RoleAsk(organization_name="Select Board", role_id="clerk", role_label="Clerk", names=["Clerk", "Town Clerk"])


def _claim(ask: RoleAsk, quote: str, filled_by: FilledBy, established: bool = True) -> RoleClaim:
    answer = RoleAnswer(established=established, label=ask.role_label if established else "", filled_by=filled_by, maximum_memberships=None, quote=quote)
    return RoleClaim(ask=ask, answer=answer)


def _outcomes(claims: list[RoleClaim]):
    return role_outcomes(claims, [_CHARTER, _STATUTE], _LAW, _VERMONT, asks_per_question=2)


_FIVE_MEMBERS = "consist of five members elected at large"
_NOT_IN_THE_LAW = "seven members elected by district"


def test_one_quoted_answer_of_two_makes_the_post():
    outcomes = _outcomes([_claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS), _claim(_MEMBER, _FIVE_MEMBERS, FilledBy.ELECTED_BY_VOTERS)])

    [member] = outcomes.posts
    assert (member.role, member.organization_id) == ("member", "Select Board")
    assert member.extras.selection_method == SelectionMethod.ELECTED_BY_VOTERS
    [source] = member.sources
    assert (source.url, source.extras.law_version_id) == (_CHARTER.source_url, "charter")
    assert source.note == "The Selectboard shall consist of five members elected at large."
    assert source.extras.matched_in == QuoteScope.SENTENCE


def test_the_log_says_per_role_what_the_answers_found_and_what_verify_made_of_it():
    claims = [
        _claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS),
        _claim(_MEMBER, _FIVE_MEMBERS, FilledBy.ELECTED_BY_VOTERS),
        _claim(_CLERK, "", FilledBy.NOT_STATED, established=False),
        _claim(_CLERK, "", FilledBy.NOT_STATED, established=False),
    ]

    assert role_summaries(claims, _outcomes(claims)) == [
        f"Select Board / Select Board Member: 2 of 2 found it (elected_by_voters), posted, first quote {_NOT_IN_THE_LAW!r}",
        "Select Board / Clerk: 0 of 2 found it, no post",
    ]


def test_the_log_keeps_every_quote_in_full_for_an_office_found_but_not_posted():
    long_quote = _NOT_IN_THE_LAW + " for terms of three years, " * 10
    claims = [_claim(_MEMBER, long_quote, FilledBy.ELECTED_BY_VOTERS), _claim(_MEMBER, long_quote, FilledBy.ELECTED_BY_VOTERS), _claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS)]

    assert role_summaries(claims, _outcomes(claims)) == [
        f"Select Board / Select Board Member: 3 of 3 found it (elected_by_voters), asked again, quotes {[long_quote, _NOT_IN_THE_LAW]!r}",
    ]


def test_the_rejected_quotes_are_the_roles_distinct_quotes_of_an_established_office():
    claims = [
        _claim(_MEMBER, "elected to each board", FilledBy.ELECTED_BY_VOTERS),
        _claim(_MEMBER, "elected to each board", FilledBy.ELECTED_BY_VOTERS),
        _claim(_MEMBER, "", FilledBy.NOT_STATED, established=False),
        _claim(_CLERK, "the board shall appoint a clerk", FilledBy.APPOINTED),
    ]

    assert rejected_quotes(claims, _MEMBER.role_id) == ["elected to each board"]


def test_a_role_both_answers_say_is_not_established_has_no_post_and_is_not_asked_again():
    outcomes = _outcomes([_claim(_MEMBER, "", FilledBy.NOT_STATED, established=False)] * 2)

    assert (outcomes.posts, outcomes.re_ask) == ([], [])


def test_a_role_with_no_quote_is_asked_again():
    outcomes = _outcomes([_claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS)] * 2)

    assert outcomes.re_ask == [_MEMBER]


def test_after_the_last_round_a_role_with_no_quote_has_no_post():
    outcomes = _outcomes([_claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS)] * 2 * MAX_ROUNDS)

    assert (outcomes.posts, outcomes.re_ask) == ([], [])


def test_the_charter_wins_over_the_general_law():
    outcomes = _outcomes([
        _claim(_CLERK, "The town clerk shall be elected at the annual meeting", FilledBy.ELECTED_BY_VOTERS),
        _claim(_CLERK, "The Selectboard shall appoint a Town Clerk", FilledBy.APPOINTED),
    ])

    [clerk] = outcomes.posts
    assert clerk.extras.selection_method == SelectionMethod.APPOINTED
    assert [source.extras.law_version_id for source in clerk.sources] == ["charter", "statute"]


def test_the_general_law_answers_where_the_charter_is_silent():
    outcomes = _outcomes([_claim(_CLERK, "The town clerk shall be elected at the annual meeting", FilledBy.ELECTED_BY_VOTERS)] * 2)

    [clerk] = outcomes.posts
    assert [source.extras.law_version_id for source in clerk.sources] == ["statute"]


def test_a_stated_method_wins_over_not_stated():
    outcomes = _outcomes([
        _claim(_CLERK, "The Selectboard shall appoint a Town Clerk", FilledBy.NOT_STATED),
        _claim(_CLERK, "The Selectboard shall appoint a Town Clerk", FilledBy.APPOINTED),
    ])

    assert outcomes.posts[0].extras.selection_method == SelectionMethod.APPOINTED


def test_two_methods_both_in_the_general_law_leave_the_method_to_the_default_with_both_cited():
    statute = _STATUTE.model_copy(update={"text": _STATUTE.text + "The selectboard shall appoint the town clerk.\n"})
    claims = [
        _claim(_CLERK, "The town clerk shall be elected at the annual meeting", FilledBy.ELECTED_BY_VOTERS),
        _claim(_CLERK, "The selectboard shall appoint the town clerk", FilledBy.APPOINTED),
    ]

    outcomes = role_outcomes(claims, [statute], _LAW, _VERMONT, asks_per_question=2)

    [clerk] = outcomes.posts
    assert clerk.extras.selection_method is None
    assert len(clerk.sources) == 2


_MANAGER = RoleAsk(organization_name="Town Officers", role_id="manager", role_label="Town Manager", names=["Town Manager"])
_CHOOSE = "The select board shall choose the town manager"


def _manager_page(page_id: str, text: str) -> GoverningLawPage:
    return GoverningLawPage(id=page_id, source_url=f"{_STATUTE_URL}/{page_id}", kind=LawKind.STATUTE, text=f"- **§ 2. Manager**\n{text}\n")


def test_a_quote_without_the_words_for_the_method_still_cites_the_office_without_one():
    found = citation(_claim(_MANAGER, _CHOOSE, FilledBy.APPOINTED), [_manager_page("chooses", f"{_CHOOSE}.")], _LAW)

    assert found is not None and found.selection_method is None


def test_a_page_that_shows_the_method_wins_over_one_that_only_names_the_office():
    pages = [_manager_page("chooses", f"{_CHOOSE}."), _manager_page("appoints", f"{_CHOOSE}, who is appointed for a term.")]

    found = citation(_claim(_MANAGER, _CHOOSE, FilledBy.APPOINTED), pages, _LAW)

    assert found is not None and (found.law_version_id, found.selection_method) == ("appoints", SelectionMethod.APPOINTED)


def test_the_same_quote_twice_is_cited_once():
    outcomes = _outcomes([_claim(_MEMBER, _FIVE_MEMBERS, FilledBy.ELECTED_BY_VOTERS)] * 2)

    assert len(outcomes.posts[0].sources) == 1


def test_the_label_is_the_laws_name_for_the_office():
    answer = RoleAnswer(established=True, label="Selectboard member", filled_by=FilledBy.ELECTED_BY_VOTERS, maximum_memberships=5, quote=_FIVE_MEMBERS)

    [member] = _outcomes([RoleClaim(ask=_MEMBER, answer=answer)]).posts

    assert (member.label, member.maximum_memberships) == ("Selectboard member", 5)


def test_a_law_that_states_no_number_leaves_the_count_empty():
    [member] = _outcomes([_claim(_MEMBER, _FIVE_MEMBERS, FilledBy.ELECTED_BY_VOTERS)]).posts

    assert member.maximum_memberships is None


_STATUTE_CLERK = "The town clerk shall be elected at the annual meeting"


def _unquoted(claims: list[RoleClaim], governing_law_config: GoverningLawConfig, governing_law: GoverningLaw = _LAW) -> list[str]:
    posts = role_outcomes(claims, [_CHARTER, _STATUTE], governing_law, governing_law_config, asks_per_question=2).posts
    return unquoted_charter_urls(posts, [_CHARTER, _STATUTE], governing_law, governing_law_config, [_MEMBER.organization_name])


def test_a_governing_charter_no_post_quotes_is_named_as_not_the_charter():
    assert _unquoted([_claim(_CLERK, _STATUTE_CLERK, FilledBy.ELECTED_BY_VOTERS)] * 2, _CITY) == [_CHARTER.source_url]


def test_a_governing_charter_with_no_post_at_all_is_named_as_not_the_charter():
    assert _unquoted([_claim(_MEMBER, "", FilledBy.NOT_STATED, established=False)] * 2, _CITY) == [_CHARTER.source_url]


def test_a_governing_charter_one_post_quotes_is_the_charter():
    assert _unquoted([_claim(_MEMBER, _FIVE_MEMBERS, FilledBy.ELECTED_BY_VOTERS)] * 2, _CITY) == []


def test_a_governing_charter_quoted_only_for_an_officer_is_named_as_not_the_charter():
    """Estacada: the page kept as its charter quotes the city manager clause, and nothing about the council."""
    town_clerk = _CLERK.model_copy(update={"organization_name": "Town Officers"})

    assert _unquoted([_claim(town_clerk, "The Selectboard shall appoint a Town Clerk", FilledBy.APPOINTED)] * 2, _CITY) == [_CHARTER.source_url]


def test_a_charter_the_general_law_may_wholly_fill_is_not_checked():
    assert _unquoted([_claim(_CLERK, _STATUTE_CLERK, FilledBy.ELECTED_BY_VOTERS)] * 2, _VERMONT) == []


def test_a_general_law_place_has_no_charter_to_check():
    general_law = _LAW.model_copy(update={"kind": GoverningLawKind.GENERAL_LAW})

    assert _unquoted([_claim(_CLERK, _STATUTE_CLERK, FilledBy.ELECTED_BY_VOTERS)] * 2, _CITY, general_law) == []


def _context(
    claims: list[RoleClaim], stopped_at_cost_cap: bool = False, governing_law_config: GoverningLawConfig = _VERMONT
) -> OrganizationsCollectorContext:
    return OrganizationsCollectorContext(
        pipeline_run_id="run-1",
        current_state=OrganizationsCollectorStep.VERIFY,
        data=OrganizationsCollectorData(
            jurisdiction_ocdid="ocd-jurisdiction/country:us/state:vt/place:stowe/government",
            config=OrganizationsCollectorConfig(
                name="Stowe town",
                governing_law=_LAW,
                jurisdiction_config=merged_config(ConfigFile(), ConfigFile(governing_law=governing_law_config)),
                government_form=None,
            ),
            governing_law_pages=[_CHARTER, _STATUTE],
            claims=claims,
            stopped_at_cost_cap=stopped_at_cost_cap,
        ),
    )


@pytest.mark.asyncio
async def test_verify_sends_the_unquoted_back_to_extract():
    next_context, next_state = await verify(MagicMock(), MagicMock(), _context([_claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS)] * 2), MagicMock())

    assert next_state == OrganizationsCollectorStep.EXTRACT
    assert next_context.data.pending_asks == [_MEMBER]


@pytest.mark.asyncio
async def test_verify_goes_to_write_once_every_role_is_decided():
    _, next_state = await verify(MagicMock(), MagicMock(), _context([_claim(_MEMBER, _FIVE_MEMBERS, FilledBy.ELECTED_BY_VOTERS)] * 2), MagicMock())

    assert next_state == OrganizationsCollectorStep.WRITE


@pytest.mark.asyncio
async def test_verify_asks_nothing_again_once_the_cap_stopped_extract():
    claims = [_claim(_MEMBER, _NOT_IN_THE_LAW, FilledBy.ELECTED_BY_VOTERS)] * 2

    next_context, next_state = await verify(MagicMock(), MagicMock(), _context(claims, stopped_at_cost_cap=True), MagicMock())

    assert next_state == OrganizationsCollectorStep.WRITE
    assert next_context.data.outcomes is not None and next_context.data.outcomes.re_ask == [_MEMBER]


@pytest.mark.asyncio
async def test_verify_reports_a_governing_charter_no_post_quotes():
    context = _context([_claim(_CLERK, _STATUTE_CLERK, FilledBy.ELECTED_BY_VOTERS)] * 2, governing_law_config=_CITY)

    next_context, next_state = await verify(MagicMock(), MagicMock(), context, MagicMock())

    assert next_state == OrganizationsCollectorStep.WRITE
    assert next_context.data.unquoted_charter_urls == [_CHARTER.source_url]


@pytest.mark.asyncio
async def test_a_capped_run_does_not_report_its_unquoted_charter():
    context = _context([_claim(_CLERK, _STATUTE_CLERK, FilledBy.ELECTED_BY_VOTERS)] * 2, stopped_at_cost_cap=True, governing_law_config=_CITY)

    next_context, _ = await verify(MagicMock(), MagicMock(), context, MagicMock())

    assert next_context.data.unquoted_charter_urls == []
