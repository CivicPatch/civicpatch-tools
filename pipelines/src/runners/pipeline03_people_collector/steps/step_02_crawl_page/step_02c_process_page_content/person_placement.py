"""Which of ours each scraped person sits on. Rules first: the person's own role, then the words of the
organization label. What they leave open goes to Jev, and to the model when Jev is unsure, both shown the
page's headings; "none" leaves the record to ingest, which keeps it in the default organization."""

import asyncio
from typing import Dict, List, Sequence

from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict

import services.open_router.llm as open_router_llm
import services.open_router.prompts as open_router_prompts
from runners.pipeline03_people_collector.constants import JEV_CONFIDENCE_FLOOR, MATCH_MAX_OUTPUT_TOKENS
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.organization_match import (
    PlaceWords,
    match_by_words,
    match_response_schema,
    place_words,
    with_role_aliases,
    without_default,
)
from services.open_router import decisions
from services.open_router.prompts import NO_ORGANIZATION
from shared.schemas import KnownOrganization, SelectionMethod
from shared.utils.statuses import OrganizationPlacedBy
from shared.utils.label_parser import parse_label
from shared.utils.taxonomy import MEMBER_ROLE_ID, Taxonomy, lookup_key
from utils import log_utils

PROMPT_NAME = "person_organization"
JEV_PROMPT_NAME = "person_organization_jev"


class PageHeadings(BaseModel):
    title: str | None = None
    first_heading: str | None = None


class RulesPersonOrganizationPlacement(BaseModel):
    # False when the rules cannot say and a model must; `organization_name` None then, or for "no listed body".
    settled: bool
    organization_name: str | None = None
    placed_by: OrganizationPlacedBy | None = None


class PersonOrganizationPlacement(BaseModel):
    # None for "no listed body": ingest places the record in the default organization.
    organization_name: str | None
    placed_by: OrganizationPlacedBy | None


_OPEN = RulesPersonOrganizationPlacement(settled=False)
# Open with no listed body to ask about: ingest places it.
_UNPLACED = PersonOrganizationPlacement(organization_name=None, placed_by=None)


def page_headings(html: str | bytes) -> PageHeadings:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    heading = soup.find("h1")
    first_heading = heading.get_text(" ", strip=True) if heading else ""
    return PageHeadings(title=title or None, first_heading=first_heading or None)


def _is_position(role: str, taxonomy: Taxonomy) -> bool:
    return taxonomy.role_ids.get(role) == MEMBER_ROLE_ID or taxonomy.selection_methods.get(role) == SelectionMethod.ELECTED_BY_MEMBERS


def _held_roles(organization: KnownOrganization, taxonomy: Taxonomy) -> set[str]:
    held = (taxonomy.role_aliases.get(lookup_key(label)) for label in organization.role_labels)
    return {role for role in held if role is not None}


def _named(text: str, place: PlaceWords) -> str | None:
    match = match_by_words(text, place)
    return match.names[0] if len(match.names) == 1 and not match.uncertain else None


class LabelReading(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Post roles other than member ("Treasurer"); member and member roles ("Chair") name no organization alone.
    post_roles: list[str]
    # The listed organizations holding those post roles, or named by the label's own words.
    organizations: list[str]
    # Every word read and every role one of those post roles: nothing in the label could name a board.
    only_post_roles: bool


def _holding(post_roles: list[str], place: PlaceWords, taxonomy: Taxonomy) -> list[str]:
    return [known.name for known in place.candidates if any(role in _held_roles(known, taxonomy) for role in post_roles)]


def _reading(label: str, place: PlaceWords, taxonomy: Taxonomy) -> LabelReading:
    parsed = parse_label(label, taxonomy)
    post_roles = [role for role in parsed.roles if not _is_position(role, taxonomy)]
    # Words no role explains ("Deputy Treasurer") leave the role's organization unsure.
    holding = [] if parsed.unmatched else _holding(post_roles, place, taxonomy)
    named = _named(label, place)
    organizations = holding if named is None or named in holding else [*holding, named]
    only_post_roles = len(post_roles) == len(parsed.roles) and not parsed.unmatched
    return LabelReading(post_roles=post_roles, organizations=organizations, only_post_roles=only_post_roles)


def _in_default(place: PlaceWords) -> RulesPersonOrganizationPlacement:
    default = place.defaults[0].name if place.defaults else None
    return RulesPersonOrganizationPlacement(settled=True, organization_name=default, placed_by=OrganizationPlacedBy.ROLE)


def _by_heading(organization_label: str | None, place: PlaceWords) -> RulesPersonOrganizationPlacement:
    named = _named(organization_label, place) if organization_label else None
    if named is None:
        return _OPEN
    return RulesPersonOrganizationPlacement(settled=True, organization_name=named, placed_by=OrganizationPlacedBy.HEADING)


def placed_by_rules(organization_label: str | None, label: str, place: PlaceWords, taxonomy: Taxonomy) -> RulesPersonOrganizationPlacement:
    reading = _reading(label, place, taxonomy)
    if len(reading.organizations) == 1:
        return RulesPersonOrganizationPlacement(settled=True, organization_name=reading.organizations[0], placed_by=OrganizationPlacedBy.ROLE)
    if reading.post_roles and not reading.organizations:
        return _in_default(place) if reading.only_post_roles else _OPEN
    return _by_heading(organization_label, place)


async def _asked(
    person: tuple[str | None, str],
    candidates: List[KnownOrganization],
    headings: PageHeadings,
    pipeline_run_id,
    jurisdiction_ocdid: str,
    place_name: str,
    source_url: str,
) -> PersonOrganizationPlacement:
    organization_label, label = person
    choices = [known.name for known in candidates]
    state = {
        "place": place_name,
        "page_title": headings.title,
        "page_heading": headings.first_heading,
        "organization_label": organization_label,
        "person_label": label,
    }
    jev = await decisions.choose(
        pipeline_run_id,
        jurisdiction_ocdid,
        JEV_PROMPT_NAME,
        source_url,
        state,
        open_router_prompts.PERSON_ORGANIZATION_INSTRUCTIONS,
        open_router_prompts.person_organization_criteria(candidates),
    )
    if (jev.confidence or 0) >= JEV_CONFIDENCE_FLOOR:
        return PersonOrganizationPlacement(organization_name=jev.choice if jev.choice in choices else None, placed_by=OrganizationPlacedBy.JEV)
    answer = await open_router_llm.run_prompt(
        pipeline_run_id,
        jurisdiction_ocdid,
        open_router_prompts.person_organization_prompt(),
        prompt_name=PROMPT_NAME,
        response_schema=match_response_schema(choices),
        content=open_router_prompts.person_organization_question(
            place_name, headings.title, headings.first_heading, organization_label, label, candidates
        ),
        max_output_tokens=MATCH_MAX_OUTPUT_TOKENS,
        source_url=source_url,
    )
    picked = getattr(answer, "organization", NO_ORGANIZATION)
    log_utils.get_pipeline_run_logger(jurisdiction_ocdid).warning(
        f"Organization by the model, Jev unsure ({jev.confidence}): {label!r} under {organization_label!r} -> {picked}"
    )
    return PersonOrganizationPlacement(organization_name=picked if picked in choices else None, placed_by=OrganizationPlacedBy.LLM)


async def person_organization_placements(
    people: Sequence[tuple[str | None, str]],
    organizations: List[KnownOrganization],
    taxonomy: Taxonomy,
    headings: PageHeadings,
    pipeline_run_id,
    jurisdiction_ocdid: str,
    place_name: str,
    source_url: str,
) -> List[PersonOrganizationPlacement]:
    """Each (organization label, label)'s organization and what decided it; one ask per distinct open pair."""
    place = place_words(with_role_aliases(organizations, taxonomy), taxonomy, place_name)
    by_rules = [placed_by_rules(organization_label, label, place, taxonomy) for organization_label, label in people]
    # As configured: the rules' alias-widened roles would list "trustee" beside "Trustee" in the ask.
    candidates = without_default(organizations)
    # With no listed body to choose, there is nothing to ask: ingest places every open record.
    open_people = list(dict.fromkeys(person for person, placement in zip(people, by_rules) if not placement.settled)) if candidates else []
    asked = await asyncio.gather(
        *[_asked(person, candidates, headings, pipeline_run_id, jurisdiction_ocdid, place_name, source_url) for person in open_people]
    )
    answers: Dict[tuple[str | None, str], PersonOrganizationPlacement] = dict(zip(open_people, asked))
    return [
        PersonOrganizationPlacement(organization_name=placement.organization_name, placed_by=placement.placed_by) if placement.settled else answers.get(person, _UNPLACED)
        for person, placement in zip(people, by_rules)
    ]
