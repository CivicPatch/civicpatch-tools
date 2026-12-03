"""The publishers whose directories list the codes they host. Pure: each turns its directory's text
into entries; the shell in `charter_links_build` fetches or reads that text."""

from typing import Callable, Optional

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, TypeAdapter

from .charter_directories import DirectoryEntry

STATE_PLACEHOLDER = "{STATE}"
# ICC lists "City of Albany" and "Clatsop County"; Municode a bare "Albany" or "Clackamas County".
ICC_TITLES = ("{lsad} of {place}", "{place} {lsad}")
MUNICODE_TITLES = ("{place}", "{place} {lsad}")


class Publisher(BaseModel, frozen=True):
    name: str
    url: str
    # Set for a publisher that refuses agents: a person opens `url` in a browser and saves it under this name.
    saved_as: Optional[str]
    entries: Callable[[str, str], list[DirectoryEntry]]


class MunicodeClient(BaseModel, frozen=True):
    client_name: str = Field(alias="ClientName")
    url: str = Field(alias="Url")


def icc_entries(directory_html: str, state: str) -> list[DirectoryEntry]:
    soup = BeautifulSoup(directory_html, "html.parser")
    return [
        DirectoryEntry(name=link.get_text(" ", strip=True), url=str(link["href"]), titles=ICC_TITLES)
        for link in soup.select(f"div.state.{state.upper()} a.codeLink[href]")
    ]


def municode_entries(clients_json: str, _state: str) -> list[DirectoryEntry]:
    clients = TypeAdapter(list[MunicodeClient]).validate_json(clients_json)
    return [DirectoryEntry(name=client.client_name, url=client.url, titles=MUNICODE_TITLES) for client in clients]


ICC = Publisher(name="ICC Code Solutions", url="https://www.icccodesolutions.org/text-library/", saved_as=None, entries=icc_entries)
MUNICODE = Publisher(
    name="Municode",
    url=f"https://api.municode.com/Clients/stateAbbr?stateAbbr={STATE_PLACEHOLDER}",
    saved_as="municode.json",
    entries=municode_entries,
)
PUBLISHERS = (ICC, MUNICODE)


def directory_url(publisher: Publisher, state: str) -> str:
    return publisher.url.replace(STATE_PLACEHOLDER, state.upper())


def missing_exports(publishers: tuple[Publisher, ...], saved_files: set[str]) -> list[Publisher]:
    return [publisher for publisher in publishers if publisher.saved_as and publisher.saved_as not in saved_files]
