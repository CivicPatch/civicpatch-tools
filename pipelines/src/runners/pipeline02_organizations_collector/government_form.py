"""When cp.org hands a run government form choices, the law is asked which one it gives the place. A
form is saved only with a quote naming one of its bodies or offices, and cp.org keeps a person's form
over a run's. With no form saved, the run carries on with every form's roles."""

from typing import List

import httpx
import requests
import services.civicpatch_api as civicpatch_api
import services.open_router.llm as open_router_llm
import services.open_router.governing_law_prompts as governing_law_prompts
from .schemas import GovernmentFormAnswer, OrganizationsCollectorContext
from .sections import GoverningLawPage
from shared.schemas import GovernmentForm, JurisdictionExtras, RunFormSource, Source, SourceExtras
from shared.utils.citation import supporting_quote
from shared.utils.id_utils import parse_jurisdiction_ocdid
from shared.utils.layered_config import MergedConfig, derived_organizations
from utils.log_utils import PipelineRunLogger

PROMPT_NAME = "government_form"


def answered_government_form(answer: GovernmentFormAnswer, allowed: List[GovernmentForm]) -> GovernmentForm | None:
    """The government form the model picked, if it is one it was offered."""
    for government_form in allowed:
        if answer.government_form == government_form.value:
            return government_form
    return None


def form_names(config: MergedConfig, name: str, government_form: GovernmentForm) -> List[str]:
    """The form's bodies and its offices as it labels them, its quote must name one: not a role's own
    label or aliases, since "Member" would let any clause about members settle any form."""
    names: List[str] = []
    for organization in derived_organizations(config, government_form, name):
        names.append(organization.name)
        names.extend(organization.role_labels)
    return list(dict.fromkeys(names))


def form_source(quote: str, pages: List[GoverningLawPage], names: List[str]) -> Source | None:
    """The quote widened to the clause naming one of `names`, on the first page holding it."""
    for page in pages:
        found = supporting_quote(page.text, quote, names, None)
        if found is not None:
            return Source(url=page.source_url, note=found.text, extras=SourceExtras(law_version_id=page.id, matched_in=found.scope))
    return None


async def request_government_form(
    context: OrganizationsCollectorContext, client: httpx.AsyncClient, logger: PipelineRunLogger
) -> GovernmentForm | None:
    """The form saved, or None when the law settles none of the choices, the quote names none of the
    form's bodies or offices, or cp.org refused it."""
    answer = await _asked(context, logger)
    if answer is None:
        return None
    config = context.data.config
    government_form = answered_government_form(answer, config.government_form_choices)
    if government_form is None:
        logger.info(f"government_form: the law settles none of the choices, answered {answer.government_form!r}")
        return None
    source = form_source(answer.quote, context.data.governing_law_pages, form_names(config.jurisdiction_config, config.name, government_form))
    if source is None:
        logger.warning(f"government_form: {government_form.value}'s quote names none of its bodies or offices: {answer.quote!r}")
        return None
    extras = JurisdictionExtras(
        extras_government_form=government_form,
        extras_government_form_source=RunFormSource(pipeline_run_id=context.pipeline_run_id, quote=source),
    )
    try:
        await civicpatch_api.patch_jurisdiction_extras(client, context.data.jurisdiction_ocdid, extras)
    except httpx.HTTPStatusError as exc:
        # A person's form is kept over a run's; the run reads the form cp.org sends next time.
        logger.warning(f"government_form: cp.org refused it: {exc}")
        return None
    logger.info(f"government_form: saved {government_form.value}, quoting {source.note!r}")
    return government_form


async def _asked(context: OrganizationsCollectorContext, logger: PipelineRunLogger) -> GovernmentFormAnswer | None:
    """The law first, the question last, as every question of the run, so the law stays the cached prefix."""
    law = context.data.selected_governing_law_text
    assert law is not None, "SELECT_SECTIONS leaves the law for CHOOSE_FORM"
    level = parse_jurisdiction_ocdid(context.data.jurisdiction_ocdid).level
    question = governing_law_prompts.governing_form_question(context.data.config.government_form_choices, level)
    try:
        response = await open_router_llm.run_prompt(
            context.pipeline_run_id,
            context.data.jurisdiction_ocdid,
            governing_law_prompts.governing_law_reader_prompt(),
            prompt_name=PROMPT_NAME,
            response_schema=GovernmentFormAnswer,
            content=f"{law}\n\n{question}",
        )
        return GovernmentFormAnswer.model_validate(response)
    # What run_prompt raises once its retries are spent: an unreadable or missing answer, OpenRouter unreachable,
    # and, as ValueError too, a law past the input limit or no OPEN_ROUTER_TOKEN.
    except (ValueError, requests.RequestException) as error:
        logger.warning(f"government_form: unanswered, asking about every form: {type(error).__name__}")
        return None
