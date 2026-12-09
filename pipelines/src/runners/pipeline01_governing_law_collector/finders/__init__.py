"""What governs a jurisdiction, and where its texts are: a search for the charter, starting from the urls its
laws give, with the statutes its laws cite beside it; a state with no law block at all finds only those."""

from . import classification, page_check, search
from ..schemas import FinderAnswer, GoverningLawCollectorConfig, LawTarget, LawUrl, as_law_urls
from shared.schemas import FoundBy, LawKind, Law
from shared.utils.layered_config import GoverningLawConfig, resolve_classification
from utils.log_utils import PipelineRunLogger

CHARTER_DESCRIPTION = "municipal or county charter"
CHARTER_SKIP_WORDS = ["school"]
SEARCH_STARTS = (LawKind.CHARTER, LawKind.CODE)


def charter_target(governing_law: GoverningLawConfig) -> LawTarget:
    return LawTarget(
        kind=LawKind.CHARTER,
        description=CHARTER_DESCRIPTION,
        terms=governing_law.charter_terms,
        skip_words=CHARTER_SKIP_WORDS,
        kept_labels=page_check.CHARTER_LABELS,
    )


async def find(
    config: GoverningLawCollectorConfig, pipeline_run_id: str, jurisdiction_ocdid: str, logger: PipelineRunLogger
) -> FinderAnswer:
    governing_law = config.governing_law
    if governing_law is None:
        return classification.find(statute_urls(config.laws))
    return await _by_search(governing_law, config, listed_urls(config.laws), pipeline_run_id, jurisdiction_ocdid, logger)


def listed_urls(laws: list[Law]) -> list[str]:
    """A charter's or code library's url, where the search starts."""
    return [source.url for source in laws if source.kind in SEARCH_STARTS]


def statute_urls(laws: list[Law]) -> list[LawUrl]:
    """The state's statutes, which a place's laws carry beside its own."""
    return as_law_urls([law.url for law in laws if law.kind == LawKind.STATUTE], LawKind.STATUTE)


def charter_listed(laws: list[Law]) -> bool:
    """A person says the place has a charter, so a search that finds none is a miss."""
    return any(source.kind == LawKind.CHARTER for source in laws)


async def _by_search(
    governing_law: GoverningLawConfig,
    config: GoverningLawCollectorConfig,
    listed: list[str],
    pipeline_run_id: str,
    jurisdiction_ocdid: str,
    logger: PipelineRunLogger,
) -> FinderAnswer:
    classification_id = resolve_classification(governing_law, config.name, None)
    target = charter_target(governing_law)
    is_target = page_check.page_test(target, config.name, pipeline_run_id, jurisdiction_ocdid)
    found = await search.find(target, is_target, listed, config.name, config.url, pipeline_run_id, jurisdiction_ocdid, logger)
    return FinderAnswer(
        found_by=FoundBy.SEARCH,
        classification=classification_id,
        law_urls=[*found.law_urls, *statute_urls(config.laws)],
        tried=found.tried,
    )
