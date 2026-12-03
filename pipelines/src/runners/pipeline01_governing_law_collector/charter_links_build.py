"""A state's charter links files, built from the directories of `PUBLISHERS`. A publisher that refuses
agents is read from the file a person saved in `charter_links/<state>/`; with one missing it says what
to save and writes nothing. Needs the network, so a task to run by hand, never CI:

    mise run build-charter-links -- <state> <open-data data_source dir>
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

import yaml

from shared.schemas import JurisdictionLevel
from shared.utils.id_utils import parse_jurisdiction_ocdid
from .charter_directories import DirectoryEntry, Jurisdiction, Matches, matched, with_jurisdictions
from .charter_links import CHARTER_LINKS_DIR
from .charter_publishers import PUBLISHERS, Publisher, directory_url, missing_exports
from .fetchers import plain

LEVELS = (JurisdictionLevel.LOCAL, JurisdictionLevel.COUNTIES)
JURISDICTIONS_FILE = "jurisdictions.yml"


def read_jurisdictions(data_source: Path, state: str) -> list[Jurisdiction]:
    jurisdictions = []
    for level in LEVELS:
        path = data_source / state / level / JURISDICTIONS_FILE
        if path.exists():
            listed = (yaml.safe_load(path.read_text()) or {}).get("jurisdictions") or []
            jurisdictions = [*jurisdictions, *(Jurisdiction(id=row["id"], name=row["name"]) for row in listed)]
    return jurisdictions


async def read_directory(publisher: Publisher, state: str) -> str:
    if publisher.saved_as:
        return (CHARTER_LINKS_DIR / state / publisher.saved_as).read_text()
    page = await plain.fetch(directory_url(publisher, state))
    return page.body.decode("utf-8", "replace")


async def directory_entries(state: str) -> list[DirectoryEntry]:
    entries: list[DirectoryEntry] = []
    for publisher in PUBLISHERS:
        entries = [*entries, *publisher.entries(await read_directory(publisher, state), state)]
    return entries


def saved_files(state: str) -> set[str]:
    folder = CHARTER_LINKS_DIR / state
    return {path.name for path in folder.iterdir()} if folder.exists() else set()


def ask_for(state: str, publishers: list[Publisher]) -> None:
    print("Save these from a browser first, then run this again (a publisher with no clients there saves as []):")
    for publisher in publishers:
        print(f"  {publisher.name}")
        print(f"    open  {directory_url(publisher, state)}")
        print(f"    save  {CHARTER_LINKS_DIR / state / str(publisher.saved_as)}")


def write_level(state: str, level: JurisdictionLevel, listed: dict[str, str]) -> Optional[Path]:
    """No file for a level with nothing to list and none already there."""
    path = CHARTER_LINKS_DIR / state / f"{level}.yml"
    if not listed and not path.exists():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text() if path.exists() else ""
    path.write_text(with_jurisdictions(existing, listed))
    return path


def report(matches: Matches) -> None:
    print(f"listed: {len(matches.listed)}")
    for entry in matches.unmatched:
        print(f"no jurisdiction: {entry.name}  {entry.url}")
    for ambiguous in matches.ambiguous:
        print(f"several jurisdictions: {ambiguous.entry.name}  {ambiguous.entry.url}  -> {', '.join(ambiguous.jurisdiction_ids)}")
    for twice in matches.listed_twice:
        print(f"listed twice, left out: {twice.jurisdiction_id}  {', '.join(twice.urls)}")


async def main(state: str, data_source: Path) -> int:
    missing = missing_exports(PUBLISHERS, saved_files(state))
    if missing:
        ask_for(state, missing)
        return 1
    matches = matched(await directory_entries(state), read_jurisdictions(data_source, state))
    for level in LEVELS:
        at_level = {
            jurisdiction_id: url for jurisdiction_id, url in matches.listed.items() if parse_jurisdiction_ocdid(jurisdiction_id).level == level
        }
        written = write_level(state, level, at_level)
        if written:
            print(f"wrote {written}")
    report(matches)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1].lower(), Path(sys.argv[2]))))
