from decimal import Decimal
from typing import List, Optional

from converters.page import FetchedPage
from domain.pipeline_run_context import PipelineRunContext
from pydantic import BaseModel, ConfigDict, Field
from shared.schemas import CollectedLaw, SavedLaw
from shared.utils.law_zip import LawZipEntry
from shared.utils.run_reports import GoverningLawReport
from shared.utils.pipeline_steps import GoverningLawCollectorStep
from shared.utils.statuses import PipelineRunStatus
from utils.page_links import PageLink


GoverningLawCollectorState = PipelineRunStatus | GoverningLawCollectorStep


class GoverningLawCollectorConfig(BaseModel):
    """What cp.org answers at `/pipeline_runs/{id}/collector_config` for this kind."""

    name: str
    # Read by the engine, as the scrape's is; None inherits `pipeline.yml`'s default.
    pipeline_run_cap_usd: Optional[Decimal] = None
    # The place's own laws, then its state's.
    laws: list[CollectedLaw]


class ReadPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    page: FetchedPage
    markdown: str


class ZippedPart(BaseModel):
    """Contract: `read.page` is the entry's own file (a zip of its files when it has several), stored with its text."""

    model_config = ConfigDict(frozen=True)

    entry: LawZipEntry
    read: ReadPage


class LawParts(BaseModel):
    """What FIND_SOURCES read of one law, for STORE_SOURCES to store."""

    law: SavedLaw
    # In the table of contents' order.
    part_links: List[PageLink]
    # The table of contents read when it is the whole law, with no parts; kept out of the context sent to cp.org.
    whole: Optional[ReadPage] = Field(default=None, exclude=True)
    # Contract: kept out of the context sent to cp.org, as `whole` is.
    zipped: List[ZippedPart] = Field(default=[], exclude=True)


class GoverningLawCollectorData(GoverningLawReport):
    jurisdiction_ocdid: str
    config: GoverningLawCollectorConfig
    law_parts: List[LawParts] = []


class GoverningLawCollectorContext(PipelineRunContext[GoverningLawCollectorData, GoverningLawCollectorState]):
    pass
