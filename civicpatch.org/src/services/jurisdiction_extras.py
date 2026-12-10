"""cp.org's own fields on a jurisdiction, saved at once and never a pull request: each field sent
goes to its own setter, which checks and records it."""

import services.extras_organizations as extras_organizations_service
import services.government_form as government_form_service
from core.government_form_source import recorded_form_source
from shared.schemas import JurisdictionExtras

# Each setter raises its own; the route answers all of them alike.
UNKNOWN_JURISDICTION = (
    government_form_service.UnknownJurisdiction,
    extras_organizations_service.UnknownJurisdiction,
)


async def save_jurisdiction_extras(jurisdiction_ocdid: str, extras: JurisdictionExtras, user_id: str | None) -> None:
    """Field by field, so a caller sends one field at a time to have it all or nothing. `user_id`
    is None for the service key."""
    if extras.extras_government_form is not None:
        source = recorded_form_source(extras.extras_government_form_source, user_id)
        await government_form_service.set_government_form(jurisdiction_ocdid, extras.extras_government_form, source, user_id)
    if extras.extras_organizations is not None:
        await extras_organizations_service.set_extras_organizations(jurisdiction_ocdid, extras.extras_organizations, user_id)
