import asyncio
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple, cast
from urllib.parse import urljoin

import services.open_router.llm as open_router_llm
import shared.utils.name_utils as name_utils
from pydantic import BaseModel, ValidationError
from runners.pipeline03_people_collector.constants import (
    DIVISION_REQUIREMENT_TOLERANCE,
    MINIMUM_NUM_PEOPLE,
    RELEVANCE_MAX_OUTPUT_TOKENS,
)
from runners.pipeline03_people_collector.schemas import (
    ExpectedMembership,
    Link,
    LinkFrontier,
    LinkStatus,
    PeopleArrayLLMResponseSchema,
    PeopleByName,
    PeopleCollectorContext,
    PeopleCollectorState,
    PersonSourceRecord,
    ProcessPageContentStep,
    ProgressState,
    RelevantPageResponseSchema,
    ResearchMunicipalityStep,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.content_chunks import (
    content_chunks,
    merged_relevance,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.heuristics import (
    check_page_heuristics,
    without_unnormalizable_phones,
    without_unverified_emails,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.heuristics_failure import (
    HeuristicsFailure,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.organization_match import (
    matched_organization_ids,
    organization_id_by_name,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.person_placement import (
    PageHeadings,
    PersonOrganizationPlacement,
    page_headings,
    person_organization_placements,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.organization_progress import (
    organization_needs,
    organizations_progress,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.page_prompts import (
    page_extraction_prompt,
    prompt_hash,
    relevance_prompt,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02c_process_page_content.unchanged_pages import (
    is_unchanged,
    page_content_hash,
    published_source_page,
    source_page_relevance,
)
from runners.pipeline03_people_collector.utils.link_discovery import (
    add_relevant_urls,
    anchor_texts,
    extract_names_and_designations,
    find_heuristic_urls,
    has_role_and_contact_info,
    jurisdiction_name_suffix,
    update_links,
)
from runners.pipeline03_people_collector.utils.organization_terms import (
    as_tokens,
    roles_to_look_for,
    search_phrases,
)
from shared.schemas import (
    LOCAL_IMAGE_PREFIX,
    ExtractedPersonRecord,
    KnownOrganization,
    PublishedSourcePage,
    SelectionMethod,
)
from shared.utils import (
    config_utils,
    data_path_utils,
    merge_utils,
    url_utils,
)
from shared.utils.label_parser import ParsedLabel, parse_label
from shared.utils.taxonomy import Taxonomy, build_taxonomy
from utils import log_utils
from utils.page_links import PageLink, page_links


@dataclass
class ProcessingSetup:
    roles: List[str]
    known_organizations: List[KnownOrganization]
    expected_memberships: List[ExpectedMembership]


async def _process_with_llm_in_chunks(
    source_url: str,
    pipeline_run_id,
    jurisdiction_ocdid: str,
    content: str,
    prompt: str,
    organizations: List[KnownOrganization],
    place_name: str,
    taxonomy: Taxonomy,
    headings: PageHeadings,
    seed: Optional[int],
    logger,
) -> List[PersonSourceRecord]:
    chunks = content_chunks(content, prompt)
    if len(chunks) > 1:
        logger.info(f"Content split into {len(chunks)} chunks for LLM: open_router")
    all_found: List[PersonSourceRecord] = []
    # 1-based: a row saying "chunk 1 of 3" reads without the reader doing arithmetic.
    for index, chunk in enumerate(chunks, start=1):
        found = await process_with_llm(
            source_url,
            pipeline_run_id,
            jurisdiction_ocdid,
            chunk,
            prompt,
            organizations,
            place_name,
            taxonomy,
            headings,
            seed=seed,
            chunk_index=index,
            chunk_count=len(chunks),
        )
        all_found.extend(found)
    return all_found


def required_division_count(num_target_divisions: int) -> int:
    if num_target_divisions == 0:
        return 0
    return max(1, num_target_divisions - DIVISION_REQUIREMENT_TOLERANCE)


def _names_a_division(parsed: ParsedLabel) -> bool:
    """Whether the label places the person in a division — a ward, district or seat number.

    Divisions only: `ExpectedMembership.division` is built by `divisions.filter_divisions`, so counting
    `other_designations` here compared a person against a target they were never measured on,
    and a jurisdiction with no districts could satisfy the target on a seat marker alone.
    """
    return bool(parsed.division)


def _resolved_role_ids(taxonomy: Taxonomy, records: PeopleByName) -> set[str]:
    found = set()
    for group in records.values():
        for record in group:
            canonical = parse_label(record.label, taxonomy).role
            if canonical in taxonomy.role_ids:
                found.add(taxonomy.role_ids[canonical])
    return found


def _required_role_ids(
    taxonomy: Taxonomy, expected: List[ExpectedMembership], organizations: List[KnownOrganization]
) -> set[str]:
    """Roles voters elect, outside the officers organization. A chair its board picks, or an
    officer, is recorded when a page names one, but the crawl does not keep going for it."""
    officers = {organization.id for organization in organizations if organization.meta_is_default}
    return {
        membership.role_id
        for membership in expected
        if membership.organization_id not in officers
        and taxonomy.selection_methods.get(taxonomy.role_labels.get(membership.role_id, ""))
        == SelectionMethod.ELECTED_BY_VOTERS
    }


def found_every_expected_role(
    taxonomy: Taxonomy,
    records: PeopleByName,
    expected: List[ExpectedMembership],
    organizations: List[KnownOrganization],
) -> bool:
    """Any record naming the role counts, contact details or not: this asks whether the office
    was seen at all, which is how a missing mayor keeps an otherwise complete council crawling."""
    return _required_role_ids(taxonomy, expected, organizations) <= _resolved_role_ids(taxonomy, records)


async def process_page_content(
    context: PeopleCollectorContext,
    page_to_process: Link,
) -> Tuple[LinkFrontier, ProcessPageContentStep]:
    logger = log_utils.get_pipeline_run_logger(context.data.jurisdiction_ocdid)
    logger.info(f"Step 2c: process_page_content: {page_to_process.url}")

    assert context.data.research_municipality_step is not None, (
        "should never happen — research_municipality_step is required before process_page_content"
    )

    research = context.data.research_municipality_step
    taxonomy = build_taxonomy(context.data.role_config)
    known_roles = roles_to_look_for(
        research.expected_memberships, research.known_organizations
    )
    role_names = config_utils.get_role_names(context.data.role_config)
    setup_data = ProcessingSetup(
        roles=role_names,
        known_organizations=research.known_organizations,
        expected_memberships=research.expected_memberships,
    )
    current_step = context.data.process_page_content_step
    identities = research.identities
    content = read_preprocessed_content(
        context.data.jurisdiction_ocdid, page_to_process
    )
    links = read_preprocessed_links(context.data.jurisdiction_ocdid, page_to_process)
    headings = read_page_headings(context.data.jurisdiction_ocdid, page_to_process)

    page_hash = page_content_hash(content)
    page_prompt_hash = prompt_hash(
        page_to_process.url,
        context.data.config,
        context.data.jurisdiction_ocdid,
        known_roles,
        research.known_organizations,
        research.expected_memberships,
    )
    published = published_source_page(
        context.data.config.published_source_pages, page_to_process.url
    )
    if published is not None and not is_unchanged(
        published, page_hash, page_prompt_hash
    ):
        published = None
    if published:
        logger.info(
            f"Unchanged since {published.read_source_page_id}, using the published reading: "
            f"{page_to_process.url}"
        )
        frontier, is_relevant = apply_relevance(
            context,
            page_to_process,
            links,
            source_page_relevance(published),
            known_roles,
            research.known_organizations,
            research.expected_memberships,
        )
    else:
        frontier, is_relevant = await check_page_relevance(
            context,
            page_to_process,
            content,
            links,
            known_roles,
            research.known_organizations,
            research.expected_memberships,
        )
    frontier = frontier.update_link(
        page_to_process.url,
        page_hash=page_hash,
        prompt_hash=page_prompt_hash,
        unchanged_since_source_page_id=published.read_source_page_id
        if published
        else None,
    )
    if not is_relevant:
        return frontier, current_step

    if published:
        known = await rematched_records(
            published.known_records, context, research.known_organizations, headings, page_to_process.url
        )
        extraction = source_page_extraction(published, known, current_step, identities)
    else:
        extraction = await collect_page_records(
            context,
            page_to_process,
            content,
            headings,
            research.known_organizations,
            research.expected_memberships,
            current_step,
            identities,
            logger,
        )
    updated_records = extraction.records

    updated_progress = calculate_progress(
        taxonomy, current_step.progress, updated_records, setup_data
    )

    if extraction.heuristics_passed:
        frontier = update_links(
            context.data.config.url,
            frontier,
            page_to_process,
            logger,
            taxonomy,
            role_names,
            updated_records,
            organization_needs(
                research.known_organizations,
                research.expected_memberships,
                updated_records,
                taxonomy,
            ),
        )
    else:
        frontier = frontier.mark_status(
            page_to_process.url, LinkStatus.PROCESSED_HEURISTICS_FAIL
        )
    frontier = frontier.update_link(
        page_to_process.url,
        heuristics_failures=extraction.heuristics_failures,
        organization_ids=extraction.organization_ids,
    )

    return frontier, ProcessPageContentStep(
        progress=updated_progress,
        records=updated_records,
    )


def _resolve_candidate_urls(
    response: RelevantPageResponseSchema,
    page_url: str,
    links: List[PageLink],
    known_roles: list[str],
    config_name: Optional[str],
    designations: list[str],
    logger,
) -> Tuple[list[str], Optional[dict]]:
    if response.relevant_urls:
        # The model sometimes shortens a link to its path, which has no host to keep it on the site.
        urls = [urljoin(page_url, url) for url in response.relevant_urls]
        texts = anchor_texts(links)
        return urls, {
            url: (None, texts.get(url_utils.canonical_url(url))) for url in urls
        }
    combined_designations = designations + known_roles  # token-exact matching
    roles = known_roles + jurisdiction_name_suffix(config_name)  # substring matching
    heuristic_urls = find_heuristic_urls(links, combined_designations, roles=roles)
    if heuristic_urls:
        logger.info(
            f"LLM returned 0 relevant URLs — falling back to {len(heuristic_urls)} heuristic URL(s)"
        )
        return list(heuristic_urls.keys()), heuristic_urls
    return [], None


async def check_page_relevance(
    context: PeopleCollectorContext,
    page_to_process: Link,
    content: str,
    links: List[PageLink],
    known_roles: list[str],
    known_organizations: List[KnownOrganization],
    expected_memberships: List[ExpectedMembership],
) -> Tuple[LinkFrontier, bool]:
    prompt = relevance_prompt(
        page_to_process.url, context.data.config, known_roles, known_organizations
    )
    chunks = content_chunks(content, prompt)
    answers: List[RelevantPageResponseSchema] = []
    logger = log_utils.get_pipeline_run_logger(context.data.jurisdiction_ocdid)
    for index, chunk in enumerate(chunks, start=1):
        try:
            raw_response = await open_router_llm.run_prompt(
                context.pipeline_run_id,
                context.data.jurisdiction_ocdid,
                prompt,
                prompt_name="relevant_page",
                response_schema=RelevantPageResponseSchema,
                content=chunk,
                source_url=page_to_process.url,
                chunk_index=index,
                chunk_count=len(chunks),
                max_output_tokens=RELEVANCE_MAX_OUTPUT_TOKENS,
                # A run-out repeats at the same cap: one bad answer costs one piece of a page, not the run.
                not_retried=(ValidationError,),
            )
        except ValidationError as error:
            logger.warning(
                f"Relevance answer failed for {page_to_process.url}, piece {index}: {error}"
            )
            continue
        answers.append(RelevantPageResponseSchema.model_validate(raw_response))
    return apply_relevance(
        context,
        page_to_process,
        links,
        merged_relevance(answers),
        known_roles,
        known_organizations,
        expected_memberships,
    )


def apply_relevance(
    context: PeopleCollectorContext,
    page_to_process: Link,
    links: List[PageLink],
    response: RelevantPageResponseSchema,
    known_roles: list[str],
    known_organizations: List[KnownOrganization],
    expected_memberships: List[ExpectedMembership],
) -> Tuple[LinkFrontier, bool]:
    """Record a relevance answer and queue the links it proposed, whether the LLM just gave it
    or it came from an unchanged page's published row."""
    frontier = context.data.frontier.update_link(
        page_to_process.url,
        is_relevant=response.is_relevant,
        relevant_urls=response.relevant_urls,
    )
    existing_records = (
        context.data.process_page_content_step.records
        if context.data.process_page_content_step
        else {}
    )
    names, designations = extract_names_and_designations(existing_records)
    logger = log_utils.get_pipeline_run_logger(context.data.jurisdiction_ocdid)

    candidate_urls, url_comments = _resolve_candidate_urls(
        response,
        page_to_process.url,
        links,
        known_roles,
        context.data.config.name,
        designations,
        logger,
    )
    if candidate_urls:
        frontier = add_relevant_urls(
            candidate_urls,
            frontier,
            page_to_process.url,
            organization_needs(
                known_organizations,
                expected_memberships,
                existing_records,
                build_taxonomy(context.data.role_config),
            ),
            names,
            # Organizations and their posts as well as roles: the queue ranks a designation match
            # above reference count, and an organization whose wording no role covers had nothing to
            # match on at all.
            designations
            + as_tokens(search_phrases(known_organizations, expected_memberships)),
            logger,
            url_comments=url_comments,
        )

    if not response.is_relevant:
        frontier = frontier.mark_status(
            page_to_process.url, LinkStatus.PROCESSED_IRRELEVANT
        )

    return frontier, response.is_relevant


class PageExtraction(BaseModel):
    records: PeopleByName
    # True if any organization's extraction passed.
    heuristics_passed: bool
    heuristics_failures: List[HeuristicsFailure]
    organization_ids: List[str]


async def rematched_records(
    records: List[PersonSourceRecord],
    context: PeopleCollectorContext,
    organizations: List[KnownOrganization],
    headings: PageHeadings,
    source_url: str,
) -> List[PersonSourceRecord]:
    """A replayed page's records placed again by today's matcher, from the organization label each
    kept; a record stored before labels were kept stays where it was placed."""
    labelled = [record for record in records if record.organization_label]
    if not labelled:
        return list(records)
    placements = iter(
        await person_organization_placements(
            [(record.organization_label, record.label) for record in labelled],
            organizations,
            build_taxonomy(context.data.role_config),
            headings,
            context.pipeline_run_id,
            context.data.jurisdiction_ocdid,
            context.data.config.name or "",
            source_url,
        )
    )
    return [
        _placed(record, next(placements), organizations)
        if record.organization_label
        else record
        for record in records
    ]


def _placed(record: PersonSourceRecord, placement: PersonOrganizationPlacement, organizations: List[KnownOrganization]) -> PersonSourceRecord:
    return record.model_copy(
        update={
            "organization_id": organization_id_by_name(placement.organization_name, organizations),
            "organization_placed_by": placement.placed_by,
        }
    )


def source_page_extraction(
    source_page: PublishedSourcePage,
    records: List[PersonSourceRecord],
    current_step: ProcessPageContentStep,
    identities: Dict,
) -> PageExtraction:
    """The records the page gave last time, merged exactly as fresh ones would be. A replay is
    a full reading: without it the page's people would look absent and retire. Re-matched records
    say which bodies the page read, as a fresh read's do; unlabelled ones leave the stored list."""
    rematched = any(record.organization_label for record in records)
    return PageExtraction(
        records=merge_utils.group_people_by_name(
            identities, current_step.records, list(records)
        ),
        heuristics_passed=True,
        heuristics_failures=[],
        organization_ids=matched_organization_ids(records)
        if rematched
        else source_page.organization_ids,
    )


async def collect_page_records(
    context: PeopleCollectorContext,
    page_to_process: Link,
    content: str,
    headings: PageHeadings,
    organizations: List[KnownOrganization],
    memberships: List[ExpectedMembership],
    current_step: ProcessPageContentStep,
    identities: Dict,
    logger,
) -> PageExtraction:
    """One extraction for the page, each person carrying the organization the model picked.
    Results that fail the heuristics twice add nothing from this page."""
    found, failures = await _extract_page(
        context, page_to_process, content, organizations, memberships, headings, logger
    )
    if found is None:
        logger.warning(
            f"Failed heuristics for page after all attempts, skipping page: {page_to_process.url}"
        )
        return PageExtraction(
            records=current_step.records,
            heuristics_passed=False,
            heuristics_failures=failures,
            organization_ids=[],
        )
    return PageExtraction(
        records=merge_utils.group_people_by_name(
            identities, current_step.records, found
        ),
        heuristics_passed=True,
        heuristics_failures=failures,
        organization_ids=matched_organization_ids(found),
    )


async def _extract_page(
    context: PeopleCollectorContext,
    page_to_process: Link,
    content: str,
    organizations: List[KnownOrganization],
    memberships: List[ExpectedMembership],
    headings: PageHeadings,
    logger,
) -> Tuple[Optional[List[PersonSourceRecord]], List[HeuristicsFailure]]:
    """The page's records, each stamped with its matched organization, or None if they failed the
    heuristics twice; and the reason each failed attempt gave."""
    prompt = page_extraction_prompt(
        organizations, memberships, context.data.jurisdiction_ocdid, context.data.config.name or ""
    )
    taxonomy = build_taxonomy(context.data.role_config)
    failures: List[HeuristicsFailure] = []

    for attempt in range(2):
        seed = attempt or None
        logger.info(f"Running LLM: openrouter_seed seed={seed}")
        people_found_in_page = await _process_with_llm_in_chunks(
            page_to_process.url,
            context.pipeline_run_id,
            context.data.jurisdiction_ocdid,
            content,
            prompt,
            organizations,
            context.data.config.name or "",
            taxonomy,
            headings,
            seed,
            logger,
        )
        people_found_in_page, dropped = without_unverified_emails(
            logger, page_to_process.url, content, people_found_in_page
        )
        failures.extend(dropped)
        people_found_in_page, dropped = without_unnormalizable_phones(
            logger, page_to_process.url, people_found_in_page
        )
        failures.extend(dropped)
        failure = check_page_heuristics(
            logger, page_to_process.url, content, people_found_in_page
        )
        if failure is None:
            logger.info(f"Heuristics passed for LLM: {page_to_process.url}")
            return people_found_in_page, failures
        failures.append(failure)
        if attempt == 0:
            logger.info(
                f"Heuristics failed for LLM: open_router, retrying: {page_to_process.url}"
            )
    return None, failures


async def process_with_llm(
    source_url: str,
    pipeline_run_id,
    jurisdiction_ocdid: str,
    content: str,
    prompt: str,
    organizations: List[KnownOrganization],
    place_name: str,
    taxonomy: Taxonomy,
    headings: PageHeadings,
    seed: Optional[int] = None,
    chunk_index: Optional[int] = None,
    chunk_count: Optional[int] = None,
) -> List[PersonSourceRecord]:
    response = await open_router_llm.run_prompt(
        pipeline_run_id,
        jurisdiction_ocdid,
        prompt,
        prompt_name="elected_officials",
        response_schema=PeopleArrayLLMResponseSchema,
        content=content,
        seed=seed,
        source_url=source_url,
        chunk_index=chunk_index,
        chunk_count=chunk_count,
    )
    people = cast(PeopleArrayLLMResponseSchema, response).people
    placements = await person_organization_placements(
        [(person.organization_label, person.label) for person in people],
        organizations,
        taxonomy,
        headings,
        pipeline_run_id,
        jurisdiction_ocdid,
        place_name,
        source_url,
    )
    records = [_source_record(person, source_url, placement, organizations) for person, placement in zip(people, placements)]
    return [record for record in records if record is not None]


def _source_record(
    person: ExtractedPersonRecord, source_url: str, placement: PersonOrganizationPlacement, organizations: List[KnownOrganization]
) -> PersonSourceRecord | None:
    """One extracted person as the record cp.org receives; None for a nameless one. Every field
    the model gave passes through, so a field added later reaches cp.org without a line here."""
    name = name_utils.reorder_name_if_inverted(person.name)
    if not name.strip():
        return None
    return PersonSourceRecord.model_validate(
        {
            **person.model_dump(),
            "name": name,
            # A model sometimes shortens a link it was given in full to its path.
            "url": url_utils.format_url(urljoin(source_url, person.url))
            if person.url
            else None,
            "image": _downloaded_image(person.image),
            "source_url": source_url,
            "organization_id": organization_id_by_name(placement.organization_name, organizations),
            "organization_placed_by": placement.placed_by,
        }
    )


def _downloaded_image(image: Optional[str]) -> Optional[str]:
    """Only a photo `scrape_images` downloaded can be served. The extractor copies whatever src
    sits beside a person, and has wrapped a real `local://` hash in a url it made up."""
    return image if image and image.startswith(LOCAL_IMAGE_PREFIX) else None


def calculate_progress(
    taxonomy: Taxonomy,
    progress: ProgressState,
    records: PeopleByName,
    setup_data: ProcessingSetup,
) -> ProgressState:
    has_target_divisions = False
    num_target_divisions = sum(
        1 for membership in setup_data.expected_memberships if membership.division
    )

    valid_people = [
        p for p in records.values() if has_role_and_contact_info(taxonomy, p)
    ]
    max_people_count = len(valid_people)

    if num_target_divisions == 0:
        has_target_divisions = True
    else:
        people_with_divisions = [
            p_list
            for p_list in valid_people
            if any(_names_a_division(parse_label(p.label, taxonomy)) for p in p_list)
        ]
        if len(people_with_divisions) >= required_division_count(num_target_divisions):
            has_target_divisions = True

    return ProgressState(
        required_data=progress.required_data,
        current_data=max_people_count,
        has_target_roles=found_every_expected_role(
            taxonomy, records, setup_data.expected_memberships, setup_data.known_organizations
        ),
        has_target_divisions=has_target_divisions,
        organizations=organizations_progress(
            setup_data.known_organizations,
            setup_data.expected_memberships,
            records,
            taxonomy,
        ),
    )


def read_preprocessed_content(jurisdiction_ocdid: str, page_to_process: Link) -> str:
    cache_path = data_path_utils.get_cache_path(jurisdiction_ocdid)
    content_file_path = os.path.join(
        cache_path, page_to_process.folder_name, "preprocessed.md"
    )
    with open(content_file_path, "r", encoding="utf-8") as f:
        return f.read()


def read_page_headings(jurisdiction_ocdid: str, page_to_process: Link) -> PageHeadings:
    cache_path = data_path_utils.get_cache_path(jurisdiction_ocdid)
    html_file_path = os.path.join(cache_path, page_to_process.folder_name, "original.html")
    if not os.path.exists(html_file_path):
        return PageHeadings()
    with open(html_file_path, "rb") as f:
        return page_headings(f.read())


def read_preprocessed_links(
    jurisdiction_ocdid: str, page_to_process: Link
) -> List[PageLink]:
    cache_path = data_path_utils.get_cache_path(jurisdiction_ocdid)
    html_file_path = os.path.join(
        cache_path, page_to_process.folder_name, "preprocessed.html"
    )
    with open(html_file_path, "rb") as f:
        return page_links(f.read(), page_to_process.url)
