"""Every url a state's config and charter links name for its law, fetched and converted as a run would: does it
fetch, and is it more than a shell? Needs the network, so a task to run by hand, never CI.

    mise run check-law-urls -- /home/witch/open-data/data_source
"""

import asyncio
import sys
from enum import StrEnum
from pathlib import Path

import httpx
import yaml
from pydantic import BaseModel

from shared.utils.layered_config import ConfigFile
from . import converters
from .charter_links import CHARTER_LINKS_DIR, CHARTER_LINKS_FILES, CharterLinks, parse_charter_links
from .fetchers import RefusedByHost, plain
import services.polite as polite

STATE_FILES = "*/*/config.yml"


class ConfigUrl(BaseModel):
    config_path: str
    url: str


class UrlStatus(StrEnum):
    OK = "ok"
    NEARLY_EMPTY = "nearly_empty"
    REFUSED = "refused"
    FAILED = "failed"


class UrlCheck(BaseModel):
    config_url: ConfigUrl
    status: UrlStatus
    detail: str


def config_urls(config_path: str, config: ConfigFile) -> list[ConfigUrl]:
    """Each classification's general law, in file order, each url once."""
    governing_law = config.governing_law
    if governing_law is None:
        return []
    general_law = [url for classification in governing_law.classifications.values() for url in classification.general_law]
    return [ConfigUrl(config_path=config_path, url=url) for url in dict.fromkeys(general_law)]


def charter_links_urls(path: str, charter_links: CharterLinks) -> list[ConfigUrl]:
    if charter_links.charter_link_list is None:
        return []
    return [ConfigUrl(config_path=path, url=charter_links.charter_link_list.url)]


async def check(config_url: ConfigUrl) -> UrlCheck:
    try:
        page = await plain.fetch(config_url.url)
        markdown = converters.to_markdown(page)
    except RefusedByHost as error:
        return UrlCheck(config_url=config_url, status=UrlStatus.REFUSED, detail=str(error.status_code))
    except (httpx.HTTPError, polite.OffLimits, converters.UnsupportedContentType) as error:
        return UrlCheck(config_url=config_url, status=UrlStatus.FAILED, detail=f"{type(error).__name__}: {error}")
    status = UrlStatus.NEARLY_EMPTY if converters.is_nearly_empty(markdown) else UrlStatus.OK
    return UrlCheck(config_url=config_url, status=status, detail=f"{len(markdown.strip())} chars")


def read_config_urls(data_source: Path) -> list[ConfigUrl]:
    urls = []
    for path in sorted(data_source.glob(STATE_FILES)):
        config = ConfigFile.model_validate(yaml.safe_load(path.read_text()) or {})
        urls = [*urls, *config_urls(str(path.relative_to(data_source)), config)]
    for path in sorted(CHARTER_LINKS_DIR.glob(CHARTER_LINKS_FILES)):
        urls = [*urls, *charter_links_urls(str(path.relative_to(CHARTER_LINKS_DIR)), parse_charter_links(path.read_text()))]
    return urls


async def main(data_source: Path) -> int:
    # One at a time: most urls share a host, and a run would not hit it in parallel either.
    checks = [await check(config_url) for config_url in read_config_urls(data_source)]
    for result in checks:
        print(f"{result.status:8} {result.config_url.config_path}  {result.config_url.url}  ({result.detail})")
    return 0 if all(result.status == UrlStatus.OK for result in checks) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(Path(sys.argv[1]))))
