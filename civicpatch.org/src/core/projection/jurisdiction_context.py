"""What the fold knows of the jurisdiction it folds, as one argument down its chain."""

from pydantic import BaseModel, ConfigDict
from shared.utils.taxonomy import Taxonomy


class JurisdictionContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_ocdid: str
    taxonomy: Taxonomy
    # Each organization's id -> role id -> what it calls the role (`database.organizations.role_labels`).
    organization_role_labels: dict[str, dict[str, str]]
    # Each organization's id -> its name, but the officers one's: no "Officers Member" post.
    organization_names: dict[str, str]
