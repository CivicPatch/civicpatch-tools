from urllib.parse import urlparse

from shared.schemas import KnownOrganization
from shared.utils import id_utils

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
