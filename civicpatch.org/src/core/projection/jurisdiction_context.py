"""What the fold knows of the jurisdiction it folds, as one argument down its chain."""

from pydantic import BaseModel, ConfigDict
from shared.utils.taxonomy import Taxonomy


class JurisdictionContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    taxonomy: Taxonomy
    # Each organization's id -> the role ids it lists (`database.organizations.role_labels`).
    organization_role_ids: dict[str, list[str]]
