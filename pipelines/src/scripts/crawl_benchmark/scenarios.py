from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Tier(StrEnum):
    # A publisher or legislature: one fixed adapter each, no model.
    PUBLISHER = "publisher"
    # A law on a place's own site.
    OWN_SITE = "own_site"


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    tier: Tier
    # The law's table of contents: where every strategy starts.
    table_of_contents: str
    by_browser: bool
    # What the law is, as a model is told.
    description: str


SCENARIOS = (
    Scenario(
        name="ecode360_town_code",
        tier=Tier.PUBLISHER,
        table_of_contents="https://ecode360.com/HO0741",
        by_browser=False,
        description="a town's code of ordinances",
    ),
    Scenario(
        name="amlegal_sf_charter",
        tier=Tier.PUBLISHER,
        table_of_contents="https://codelibrary.amlegal.com/codes/san_francisco/latest/sf_charter/0-0-0-1",
        by_browser=True,
        description="the San Francisco charter",
    ),
    Scenario(
        name="ca_constitution",
        tier=Tier.PUBLISHER,
        table_of_contents="https://leginfo.legislature.ca.gov/faces/codesTOCSelected.xhtml?tocCode=CONS",
        by_browser=True,
        description="the California constitution",
    ),
    Scenario(
        name="vt_statutes_title_24",
        tier=Tier.PUBLISHER,
        table_of_contents="https://legislature.vermont.gov/statutes/title/24",
        by_browser=False,
        description="Vermont statutes, title 24 (municipal and county government)",
    ),
    Scenario(
        name="emmitsburg_charter",
        tier=Tier.OWN_SITE,
        table_of_contents="https://emmitsburg.net/towngov/charter/charter_index.htm",
        by_browser=False,
        description="the Emmitsburg, Maryland town charter",
    ),
    Scenario(
        name="scottsdale_charter",
        tier=Tier.OWN_SITE,
        table_of_contents="https://www.scottsdaleaz.gov/city-clerk/charter-history",
        by_browser=False,
        description="the Scottsdale, Arizona city charter and its amendments",
    ),
    Scenario(
        name="long_beach_ballot_measures",
        tier=Tier.OWN_SITE,
        table_of_contents="https://longbeach.gov/cityclerk/elections/approved-ballot-measures",
        by_browser=False,
        description="the ballot measures Long Beach, California voters approved",
    ),
    Scenario(
        name="kirkwood_charter",
        tier=Tier.OWN_SITE,
        table_of_contents="https://www.kirkwoodmo.org/government/city-charter",
        by_browser=True,
        description="the Kirkwood, Missouri city charter",
    ),
)
