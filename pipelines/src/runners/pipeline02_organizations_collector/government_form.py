"""When cp.org hands a run government form choices, ask Gemini to pick one and save the answer to
cp.org, which keeps it only while no form is set. The run carries on with every form when no answer
is saved. Where the choices have different governing bodies, Gemini names the body first: a page
naming a town's Select Board settles its form better than a guess at the form."""

from typing import List

import httpx
import services.civicpatch_api as civicpatch_api
import services.google_gemini.llm as google_gemini_llm
import services.google_gemini.prompts as google_gemini_prompt
from shared.schemas import GovernmentForm, JurisdictionExtras, JurisdictionLevel
from shared.utils.id_utils import parse_jurisdiction_ocdid
from shared.utils.layered_config import MergedConfig, derived_organizations
from utils.log_utils import PipelineRunLogger

PROMPT_NAME = "government_form"
BODY_PROMPT_NAME = "governing_body"


def answered_government_form(answer: dict, allowed: List[GovernmentForm]) -> GovernmentForm | None:
    """The government form the model picked, if it is one it was offered."""
    for government_form in allowed:
        if answer.get("government_form") == government_form.value:
            return government_form
    return None


def forms_by_body(config: MergedConfig, name: str, choices: List[GovernmentForm]) -> dict[str, List[GovernmentForm]]:
    """Each choice's governing body, its first organization, with the choices that have it."""
    bodies: dict[str, List[GovernmentForm]] = {}
    for government_form in choices:
        organizations = derived_organizations(config, government_form, name)
        if organizations:
            body = organizations[0].name
            bodies = {**bodies, body: [*bodies.get(body, []), government_form]}
    return bodies


def asks_body(bodies: dict[str, List[GovernmentForm]], choices: List[GovernmentForm]) -> bool:
    """Only when the body can tell choices apart, and every choice has one to name."""
    return len(bodies) > 1 and sum(len(forms) for forms in bodies.values()) == len(choices)


def answered_body(answer: dict, bodies: dict[str, List[GovernmentForm]]) -> str | None:
    """The body the model named, if it is one it was offered."""
    body = answer.get("body")
    return body if body in bodies else None


def government_form_prompt(jurisdiction_ocdid: str, name: str, allowed: List[GovernmentForm]) -> str:
    if parse_jurisdiction_ocdid(jurisdiction_ocdid).level == JurisdictionLevel.COUNTIES:
        return google_gemini_prompt.county_government_form_prompt(jurisdiction_ocdid, name, allowed)
    return google_gemini_prompt.municipal_government_form_prompt(jurisdiction_ocdid, name, allowed)


async def request_government_form(
    pipeline_run_id: str,
    jurisdiction_ocdid: str,
    name: str,
    choices: List[GovernmentForm],
    config: MergedConfig,
    client: httpx.AsyncClient,
    logger: PipelineRunLogger,
) -> GovernmentForm | None:
    """The form saved, or None when the answer named none it was offered or cp.org refused it."""
    bodies = forms_by_body(config, name, choices)
    narrowed = choices
    if asks_body(bodies, choices):
        narrowed = await _forms_of_named_body(pipeline_run_id, jurisdiction_ocdid, name, bodies, logger) or choices
    government_form = narrowed[0] if len(narrowed) == 1 else await _asked_form(pipeline_run_id, jurisdiction_ocdid, name, narrowed, logger)
    if government_form is None:
        return None
    try:
        await civicpatch_api.patch_jurisdiction_extras(client, jurisdiction_ocdid, JurisdictionExtras(extras_government_form=government_form))
    except httpx.HTTPStatusError as exc:
        # The next run asks again; a failed save is no reason to fail the run.
        logger.warning(f"government_form: cp.org refused it: {exc}")
        return None
    logger.info(f"government_form: saved {government_form.value}")
    return government_form


async def _forms_of_named_body(
    pipeline_run_id: str, jurisdiction_ocdid: str, name: str, bodies: dict[str, List[GovernmentForm]], logger: PipelineRunLogger
) -> List[GovernmentForm]:
    """The forms of the body the model named; none when it named none it was offered."""
    prompt = google_gemini_prompt.governing_body_prompt(jurisdiction_ocdid, name, list(bodies))
    answer = await google_gemini_llm.run_prompt(pipeline_run_id, jurisdiction_ocdid, prompt, prompt_name=BODY_PROMPT_NAME) or {}
    body = answered_body(answer, bodies)
    if body is None:
        logger.info(f"governing_body: no offered body in the answer {answer!r}; asking the form")
        return []
    logger.info(f"governing_body: {body}, from {answer.get('url')!r}: {answer.get('quote')!r}")
    return bodies[body]


async def _asked_form(
    pipeline_run_id: str, jurisdiction_ocdid: str, name: str, choices: List[GovernmentForm], logger: PipelineRunLogger
) -> GovernmentForm | None:
    answer = await google_gemini_llm.run_prompt(
        pipeline_run_id, jurisdiction_ocdid, government_form_prompt(jurisdiction_ocdid, name, choices), prompt_name=PROMPT_NAME
    )
    government_form = answered_government_form(answer or {}, choices)
    if government_form is None:
        logger.warning(f"government_form: no allowed government form in the answer {answer!r}; not saving")
    return government_form
