from decimal import Decimal
from typing import List, Optional

from domain.pipeline_run_context import PipelineRunContext
from pydantic import BaseModel, ConfigDict, Field
from shared.schemas import CollectedLaw, SavedLaw
from shared.utils.run_reports import GoverningLawReport
from shared.utils.pipeline_steps import GoverningLawCollectorStep
from shared.utils.statuses import PipelineRunStatus


GoverningLawCollectorState = PipelineRunStatus | GoverningLawCollectorStep


class GoverningLawCollectorConfig(BaseModel):
    """What cp.org answers at `/pipeline_runs/{id}/collector_config` for this kind."""

    name: str
    # Read by the engine, as the scrape's is; None inherits `pipeline.yml`'s default.
    pipeline_run_cap_usd: Optional[Decimal] = None
    # The place's own laws, then its state's.
    laws: list[CollectedLaw]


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
    law_parts: List[LawParts] = []


class GoverningLawCollectorContext(PipelineRunContext[GoverningLawCollectorData, GoverningLawCollectorState]):
    pass
