from decimal import Decimal
from enum import StrEnum
from typing import List, Optional

from domain.pipeline_run_context import PipelineRunContext
from pydantic import BaseModel, ConfigDict, Field
from shared.schemas import GoverningLaw, SavedLaw
from shared.utils.layered_config import GoverningLawConfig
from shared.utils.run_reports import GoverningLawReport
from shared.utils.statuses import PipelineRunStatus


class GoverningLawCollectorStep(StrEnum):
    """The governing_law_collector's own steps; the lifecycle every pipeline shares is `PipelineRunStatus`."""

    FIND_SOURCES = "FIND_SOURCES"
    STORE_SOURCES = "STORE_SOURCES"
    WRITE_GOVERNING_LAW = "WRITE_GOVERNING_LAW"


GoverningLawCollectorState = PipelineRunStatus | GoverningLawCollectorStep


class GoverningLawCollectorConfig(BaseModel):
    """What cp.org answers at `/pipeline_runs/{id}/collector_config` for this kind."""

    name: str
    # Read by the engine, as the scrape's is; None inherits `pipeline.yml`'s default.
    pipeline_run_cap_usd: Optional[Decimal] = None
    # The state's merged block, read for the place's classification; None for a state that has none yet.
    governing_law: Optional[GoverningLawConfig]
    # The place's own laws, then its state's.
    laws: list[SavedLaw]


class FetchedPage(BaseModel):
    url: str
    content_type: str
    body: bytes
    by_browser: bool


class ReadPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    page: FetchedPage
    markdown: str


class LawParts(BaseModel):
    """What FIND_SOURCES read of one law, for STORE_SOURCES to store."""

    law: SavedLaw
    part_urls: List[str]
    # The table of contents read when it is the whole law, with no parts; kept out of the context sent to cp.org.
    whole: Optional[ReadPage] = Field(default=None, exclude=True)


class GoverningLawCollectorData(GoverningLawReport):
    jurisdiction_ocdid: str
    config: GoverningLawCollectorConfig
    # The place's classification in its state's config, which pipeline 2 reads; None where the state has none.
    classification: Optional[str] = None
    law_parts: List[LawParts] = []
    governing_law: Optional[GoverningLaw] = None


class GoverningLawCollectorContext(PipelineRunContext[GoverningLawCollectorData, GoverningLawCollectorState]):
    pass
