import time
from contextlib import asynccontextmanager, suppress
from typing import Literal, Tuple, TypedDict
from urllib.parse import urlparse

from patchright.async_api import BrowserContext, Page, Playwright, Response, async_playwright
from patchright.async_api import Error as PlaywrightError
from runners.pipeline03_people_collector.constants import (
    PAGE_DEFAULT_TIMEOUT_MS,
    PAGE_NAVIGATION_TIMEOUT_MS,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02a_scrape_page.scrape_dom import (
    expand_accordions,
    flatten_shadow_root,
    html_relative_to_absolute_urls,
    inline_iframes,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02a_scrape_page.scrape_exceptions import (
    NavigationError,
    NavigationFailureReason,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02a_scrape_page.scrape_images import (
    download_images,
)
from runners.pipeline03_people_collector.steps.step_02_crawl_page.step_02a_scrape_page.scrape_wait import (
    auto_detect_and_wait,
)
import services.browser as shared_browser
import services.polite as polite
from shared.utils.url_utils import other_scheme


# Chrome upgrades http to https and blocks the page when the https certificate is bad (Bonanza, Sodaville).
NO_HTTPS_UPGRADE = (
    "--disable-features=HttpsUpgrades,HttpsFirstBalancedModeAutoEnable,HttpsFirstModeV2ForTypicallySecureUsers"
)
HTTP_SCHEME = "http"
# What `NavigationError.source` names when we, not the host or the network, kept the page unopened.
ROBOTS_SOURCE = "polite"
# No pause of our own between a host's requests: only the Crawl-delay its robots.txt asks, up to the cap.
_PAUSE_SECONDS = 0.0


@asynccontextmanager
async def _phase(logger, name: str):
    """Log how long a scrape phase took.

    These phases are network- and DOM-bound and can take minutes on a large page, and they
    used to log nothing at all — a slow scrape was indistinguishable from a hung one until
    the run either finished or did not.
    """
    started = time.monotonic()
    try:
        yield
    finally:
        logger.debug(f"{name} took {time.monotonic() - started:.1f}s")


class ScrapeOptions(TypedDict):
    image_directory: str
    scraped_urls: list[str]
    accordion_keywords: list[str]


async def scrape(logger, website_url, options=None):
    options = options or {}
    timeout = options.get("timeout", PAGE_DEFAULT_TIMEOUT_MS)
    await _obey(website_url)

    async with async_playwright() as playwright:
        try:
            browser, page, response = await _open(playwright, logger, website_url, timeout, launch_args=[])
        except NavigationError as error:
            if not _blocked_by_https_upgrade(error, website_url):
                raise
            logger.info(f"Retrying {website_url} without Chrome's https upgrade")
            browser, page, response = await _open(
                playwright, logger, website_url, timeout, launch_args=[NO_HTTPS_UPGRADE]
            )

        try:
            scraped_urls = options.get("scraped_urls")
            if scraped_urls and page.url in scraped_urls:
                logger.info(
                    f"Already scraped url: {website_url}, redirected to: {page.url}"
                )
                raise ValueError("Already scraped this URL after redirect")

            accordion_keywords = options.get("accordion_keywords")
            async with _phase(logger, "wait for content"):
                await auto_detect_and_wait(page, logger, response)
            async with _phase(logger, "expand accordions"):
                await expand_accordions(page, logger, accordion_keywords)
            async with _phase(logger, "flatten shadow roots"):
                await flatten_shadow_root(page)
            async with _phase(logger, "absolutise urls"):
                await html_relative_to_absolute_urls(page)
            async with _phase(logger, "inline iframes"):
                await inline_iframes(page, logger)

            image_directory = options.get("image_directory")
            if image_directory:
                async with _phase(logger, "download images"):
                    await download_images(browser, logger, page, image_directory)

            async with _phase(logger, "read page content"):
                content = await page.content()
            return content, page.url

        finally:
            try:
                await browser.close()
            except Exception:
                pass


async def _obey(website_url: str) -> None:
    """As pipeline 1 does: the host's robots.txt and its Crawl-delay, before the page is opened."""
    try:
        await polite.obey_host(website_url, _PAUSE_SECONDS)
    except polite.OffLimits as off_limits:
        raise _kept_out(off_limits) from off_limits


def _kept_out(off_limits: polite.OffLimits) -> NavigationError:
    reason = (
        NavigationFailureReason.DISALLOWED_BY_ROBOTS
        if isinstance(off_limits, polite.DisallowedByRobots)
        else NavigationFailureReason.OFF_LIMITS
    )
    return NavigationError(off_limits.url, reason, ROBOTS_SOURCE)


# Only a url given as http: never downgrade one the config or page gave as https.
def _blocked_by_https_upgrade(error: NavigationError, website_url: str) -> bool:
    return error.reason == NavigationFailureReason.NET_BLOCKED_BY_CLIENT and urlparse(website_url).scheme == HTTP_SCHEME


async def _open(
    playwright: Playwright, logger, website_url: str, timeout: int, launch_args: list[str]
) -> Tuple[BrowserContext, Page, Response]:
    # Workaround: Chrome's own user agent, since announcing CivicPatchBot got whole sites refused.
    browser = await shared_browser.open_browser(playwright, launch_args)
    try:
        stopped = await shared_browser.guard_hops(browser, website_url, _PAUSE_SECONDS)
        page = await browser.new_page()
        page.set_default_timeout(timeout)

        try:
            response = await _goto(page, logger, website_url)
        except NavigationError as e:
            if stopped:
                raise _kept_out(stopped[0]) from e
            if e.reason == NavigationFailureReason.NET_DNS_FAILURE:
                raise
            flipped_url = other_scheme(website_url)
            logger.info(f"Retrying {website_url} as {flipped_url}")
            try:
                response = await _goto(page, logger, flipped_url)
            except NavigationError:
                if stopped:
                    raise _kept_out(stopped[0]) from e
                raise e
        if shared_browser.is_challenge(await page.title()):
            await shared_browser.wait_out_challenge(page)
        return browser, page, response
    except BaseException:
        with suppress(PlaywrightError):
            await browser.close()
        raise


async def _goto(page, logger, url):
    network_failure_reason = None

    def handle_request_failed(request):
        nonlocal network_failure_reason
        if request.url == url or request.url == url + "/":
            if request.failure:
                network_failure_reason = request.failure

    page.on("requestfailed", handle_request_failed)

    response = None
    last_errors: list[str] = []

    wait_until_strategies: list[
        Literal["networkidle", "load", "domcontentloaded"]
    ] = ["networkidle", "load", "domcontentloaded"]
    for wait_until in wait_until_strategies:
        try:
            response = await page.goto(
                url,
                wait_until=wait_until,
                timeout=PAGE_NAVIGATION_TIMEOUT_MS,
            )
            if response:
                break
        except Exception as e:
            last_errors.append(str(e))
            logger.warning(
                f"Warning: navigation to {url} with wait_until={wait_until} failed: {e}"
            )

    if response is None or not response.ok:
        http_status = response.status if response else None
        detailed_reason = _failure_detail(network_failure_reason, last_errors)

        if http_status:
            if http_status == 403:
                reason = NavigationFailureReason.HTTP_403
            elif http_status == 429:
                reason = NavigationFailureReason.HTTP_429
            elif http_status >= 500:
                reason = NavigationFailureReason.HTTP_5XX
            else:
                reason = NavigationFailureReason.UNKNOWN
        else:
            if "ERR_NAME_NOT_RESOLVED" in detailed_reason:
                reason = NavigationFailureReason.NET_DNS_FAILURE
            elif "ERR_CONNECTION_REFUSED" in detailed_reason:
                reason = NavigationFailureReason.NET_CONNECTION_REFUSED
            elif "ERR_BLOCKED_BY_CLIENT" in detailed_reason:
                reason = NavigationFailureReason.NET_BLOCKED_BY_CLIENT
            elif "ERR_ABORTED" in detailed_reason:
                reason = NavigationFailureReason.NET_ABORTED
            elif "TIMEOUT" in detailed_reason:
                reason = NavigationFailureReason.NET_TIMEOUT
            else:
                reason = NavigationFailureReason.UNKNOWN

        logger.error(f"[{reason}] Failure at {url}. Detail: {detailed_reason}")
        raise NavigationError(url, reason, source=detailed_reason)

    return response


# Chromium aborts the pending navigation when the next wait_until strategy issues its goto, so
# ERR_ABORTED here is usually self-inflicted and hides the real reason: the timeout.
def _failure_detail(network_failure_reason: str | None, last_errors: list[str]) -> str:
    if network_failure_reason and "ERR_ABORTED" not in network_failure_reason.upper():
        detail = network_failure_reason
    elif last_errors:
        detail = last_errors[-1]
    else:
        detail = network_failure_reason or ""

    # Playwright timeouts carry a multi-line "Call log:" block; only the first line is the reason.
    return detail.splitlines()[0].upper() if detail else ""
