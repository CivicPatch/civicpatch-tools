from urllib.parse import urlparse

from shared.schemas import GovernmentForm, KnownOrganization
from shared.utils import id_utils
from shared.utils.government_forms import GOVERNMENT_FORM_DESCRIPTIONS

# A county's forms read differently from a city's: `commission` here is one board with no
# separate executive, not commissioners who each run a department.
COUNTY_GOVERNMENT_FORM_DESCRIPTIONS: dict[GovernmentForm, str] = {
    GovernmentForm.COMMISSION: "one elected board (commission, board of supervisors, commissioners "
    "court, police jury, legislature) and no separately elected executive",
    GovernmentForm.COUNCIL_MANAGER: "one elected board with an appointed administrator or manager",
    GovernmentForm.COUNTY_EXECUTIVE: "an elected board plus a separately elected county executive, "
    "mayor or parish president who does not sit on it",
    GovernmentForm.COUNTY_COURT: GOVERNMENT_FORM_DESCRIPTIONS[GovernmentForm.COUNTY_COURT],
}

_MUNICIPAL_TEST = (
    "The test between mayor_council and the one-board forms: does the chief executive sit and "
    "vote on the governing body? If they do, it is not mayor_council. Township committees, "
    "boards of supervisors or trustees, and New York towns and villages are township_board."
)
_COUNTY_TEST = (
    "A presiding county judge or chair who sits and votes on the board still counts as commission."
)
# Where county_court is offered, an elected county judge is what tells it from commission.
_COUNTY_COURT_TEST = (
    "A board led by an elected county judge who presides and votes is county_court; a board whose "
    "chair is one of its commissioners is commission."
)


# jurisdiction_ocdid: ocdid of the jurisdiction to look up
# municipality_name: display name from config (e.g. "Hayes Township")
# stale_url: the URL currently on record, which may have moved to a new domain
def find_jurisdiction_url_prompt(jurisdiction_ocdid: str, municipality_name: str, stale_url: str | None = None) -> str:
    jurisdiction_ocdid_parts = id_utils.parse_jurisdiction_ocdid(jurisdiction_ocdid)
    county = jurisdiction_ocdid_parts.county
    state = id_utils.state_name(jurisdiction_ocdid)

    county_str = county.replace("_", " ").title() if county else None
    location_parts = [municipality_name, f"{county_str} County" if county_str else None, state]
    location_str = ", ".join(p for p in location_parts if p)

    stale_domain = urlparse(stale_url).netloc.removeprefix("www.") if stale_url else None
    stale_url_hint = (
        f"\n    The domain {stale_domain} no longer serves the official government website — do not return any URL on this domain. Find where the official government website is currently hosted."
        if stale_domain else ""
    )

    return f"""
    Find the official government website for this jurisdiction: {location_str}{stale_url_hint}

    Return the homepage URL of the official local government website
    (city hall, township, village, borough, etc.) specifically for {location_str}.
    Do not return news sites, Wikipedia, county portals, or unofficial directories.

    Return a JSON object:
    ```json
    {{ "url": "https://..." }}
    ```
    If you cannot find any official government website, return:
    ```json
    {{ "url": null }}
    ```

    IMPORTANT: Return only valid JSON. Do not include any other text.
    """


# Only ever called for a jurisdiction with no posts on record — once there are posts, they
# are the answer this would be asking for, already parsed and stored.
def _usual_organizations(organizations: list[KnownOrganization]) -> str:
    hinted = [organization for organization in organizations if organization.role_labels]
    if not hinted:
        return ""
    lines = "\n".join(
        f"    - {organization.name}: usually {', '.join(organization.role_labels)}" for organization in hinted
    )
    return (
        "\n    Its government probably has these bodies and offices. Check them: list the offices"
        f" that actually exist, even ones not named here.\n{lines}\n"
    )


# organizations: the jurisdiction's organizations and the roles each usually has, from its
# government form; a hint to check, not an answer. Empty when nothing is known yet.
def research_municipality_prompt(
    jurisdiction_ocdid: str, municipality_name: str, organizations: list[KnownOrganization]
):
    jurisdiction_ocdid_parts = id_utils.parse_jurisdiction_ocdid(jurisdiction_ocdid)
    state = id_utils.state_name(jurisdiction_ocdid)
    county = jurisdiction_ocdid_parts.county
    location_parts = [municipality_name, f"{county} County" if county else None, state]
    location_str = ", ".join(p for p in location_parts if p)

    return f"""
    Provide the current elected officials for the specified city, including the Mayor (if applicable)
    and other elected members of the local government. Format the response as a JSON object.

    Municipality: {location_str}
{_usual_organizations(organizations)}
    Instructions:
    1. Identify the elected officials in the local government,
       including the Mayor (if applicable).
       1.1. For each official, extract only:
            - name: Full name only (no titles)
            - label: The office they hold, exactly as the municipality writes it
              ("Council Member, Ward 3"). One string, not split into parts.
            - organization: The body they sit on ("City Council"); if it is one of the
              bodies listed above, use that name
    3. Create a JSON object with the following structure:
       ```json
       {{
         "people": [
           {{
             "name": "Name of the official",
             "label": "Office as written",
             "organization": "Body they sit on"
           }}
         ]
       }}
       ```

    IMPORTANT: If the response contains anything other than a valid JSON object,
    it will be considered incorrect. Ensure the response is strictly JSON.
    Verify that the response is valid JSON before returning it.
    If it is not valid JSON, retry the generation.
    """


# forms: the forms the config files allow for this jurisdiction, so the answer is one of them
def municipal_government_form_prompt(
    jurisdiction_ocdid: str, municipality_name: str, forms: list[GovernmentForm]
) -> str:
    return _government_form_prompt(
        "municipality", _location(jurisdiction_ocdid, municipality_name), forms,
        GOVERNMENT_FORM_DESCRIPTIONS, _MUNICIPAL_TEST,
    )


# forms: the forms the config files allow for this county, so the answer is one of them
def county_government_form_prompt(
    jurisdiction_ocdid: str, county_name: str, forms: list[GovernmentForm]
) -> str:
    test = _COUNTY_COURT_TEST if GovernmentForm.COUNTY_COURT in forms else _COUNTY_TEST
    return _government_form_prompt(
        "county", _location(jurisdiction_ocdid, county_name), forms,
        COUNTY_GOVERNMENT_FORM_DESCRIPTIONS, test,
    )


NO_GOVERNING_BODY = "none"


# bodies: the governing body of each form config allows here ("Select Board", "Town Council"), so the answer is one
def governing_body_prompt(jurisdiction_ocdid: str, name: str, bodies: list[str]) -> str:
    choices = " or ".join(f'"{body}"' for body in bodies)
    return f"""
    Which of these elected bodies governs {_location(jurisdiction_ocdid, name)}: {choices}?
    A place may call its body by another name (a select board may be "Selectboard", "Selectmen" or "Board of
    Selectmen"; a council may be "Councilors"; a commission may be "City Commissioners"). Find a page, preferably
    the place's own site, that names it.

    Return a JSON object:
    ```json
    {{ "body": "<one of the bodies above, or {NO_GOVERNING_BODY}>", "url": "<the page's url>", "quote": "<words copied exactly from that page that name the body>" }}
    ```
    Answer "{NO_GOVERNING_BODY}" with an empty url and quote when no page names any of them.

    IMPORTANT: Return only valid JSON. Do not include any other text.
    """


# kind: the law searched for, in a word ("charter").
# description: the same at length ("municipal or county charter").
# terms: what the state calls it ("Charter", "Home Rule Charter"), so the question names the
# document as the place's own site does.
# url: the place's site when known, a hint toward the right domain; None otherwise.
def law_search_prompt(jurisdiction_ocdid: str, name: str, kind: str, description: str, terms: list[str], url: str | None) -> str:
    called = " or ".join(f'"{term}"' for term in terms)
    site = f"\n    Its official website is {url}." if url else ""
    return f"""
    Find the current {description} of {_location(jurisdiction_ocdid, name)}: the
    document the state calls a {called}, which sets up its government and offices.{site}

    Return the URL of the {kind}'s full text itself (a PDF or a web page holding the text), not a
    page that only links to it, and not a code or ordinance that is not the {kind}. Prefer the
    government's own site or the official code publisher. If the place has no {kind} online, answer
    an empty list.

    Answer only with JSON:
    ```json
    {{"urls": ["..."]}}
    ```
    """


def _location(jurisdiction_ocdid: str, name: str) -> str:
    county = id_utils.parse_jurisdiction_ocdid(jurisdiction_ocdid).county
    county_str = f"{county.replace('_', ' ').title()} County" if county else None
    parts = [name, county_str if county_str and county_str.lower() != name.lower() else None]
    return ", ".join(p for p in [*parts, id_utils.state_name(jurisdiction_ocdid)] if p)


def _government_form_prompt(
    kind: str,
    location_str: str,
    forms: list[GovernmentForm],
    descriptions: dict[GovernmentForm, str],
    test: str,
) -> str:
    choices = "\n".join(f"    - {form.value}: {descriptions[form]}" for form in forms)
    return f"""
    Which form of government does this {kind} use: {location_str}

    Answer with exactly one of these values:
{choices}

    {test}

    Return a JSON object:
    ```json
    {{ "government_form": "<value>", "source": "<url you relied on>" }}
    ```

    IMPORTANT: Return only valid JSON. Do not include any other text.
    """
