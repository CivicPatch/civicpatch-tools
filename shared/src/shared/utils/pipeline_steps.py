from enum import StrEnum


class GoverningLawCollectorStep(StrEnum):
    """The governing_law_collector's own steps; the lifecycle every pipeline shares is `PipelineRunStatus`."""

    FIND_SOURCES = "FIND_SOURCES"
    STORE_SOURCES = "STORE_SOURCES"


class OrganizationsCollectorStep(StrEnum):
    """The organizations_collector's own steps; the lifecycle every pipeline shares is `PipelineRunStatus`."""

    SELECT_SECTIONS = "SELECT_SECTIONS"
    FIND_RULES = "FIND_RULES"
    CHOOSE_FORM = "CHOOSE_FORM"
    EXTRACT = "EXTRACT"
    VERIFY = "VERIFY"
    WRITE = "WRITE"


class PeopleCollectorStep(StrEnum):
    """The people collector's own steps; the lifecycle every pipeline shares is `PipelineRunStatus`."""

    RESEARCH_MUNICIPALITY = "RESEARCH_MUNICIPALITY"
    CRAWL_PAGE = "CRAWL_PAGE"
    CLEANUP = "CLEANUP"
    REVIEW_OUTPUT = "REVIEW_OUTPUT"
    SAVE_OUTPUT = "SAVE_OUTPUT"
    SEND_SUCCESS = "SEND_SUCCESS"
    FIND_JURISDICTION_URL = "FIND_JURISDICTION_URL"
