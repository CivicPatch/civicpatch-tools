from unittest.mock import AsyncMock, patch
from urllib.robotparser import RobotFileParser

import pytest

import services.polite as polite

pytestmark = pytest.mark.unit

_GROUNDING = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQabc"


def _rules(text: str) -> RobotFileParser:
    rules = RobotFileParser()
    rules.parse(text.splitlines())
    return rules


def test_only_geminis_redirect_paths_are_grounding_redirects():
    assert polite.is_grounding_redirect(_GROUNDING)
    assert not polite.is_grounding_redirect("https://vertexaisearch.cloud.google.com/other")
    assert not polite.is_grounding_redirect("https://example.gov/grounding-api-redirect/x")


@pytest.mark.asyncio
async def test_a_grounding_redirect_is_followed_although_its_host_disallows_bots():
    disallowing = _rules("User-agent: *\nDisallow: /grounding-api-redirect\n")
    with patch.object(polite, "robots_of", new=AsyncMock(return_value=disallowing)) as robots:
        await polite.obey_host(_GROUNDING, 0.0)

    robots.assert_not_awaited()


@pytest.mark.asyncio
async def test_the_page_a_redirect_leads_to_still_answers_to_its_robots():
    disallowing = _rules("User-agent: *\nDisallow: /\n")
    with patch.object(polite, "robots_of", new=AsyncMock(return_value=disallowing)):
        with pytest.raises(polite.DisallowedByRobots):
            await polite.obey_host("https://example.gov/charter.pdf", 0.0)


@pytest.mark.asyncio
async def test_a_caller_asking_no_pause_is_not_waited_on_where_robots_asks_none():
    allowing = _rules("User-agent: *\nAllow: /\n")
    with patch.object(polite, "robots_of", new=AsyncMock(return_value=allowing)), patch.object(polite.asyncio, "sleep", new=AsyncMock()) as slept:
        await polite.obey_host("https://no-pause.example.gov/council", 0.0)
        await polite.obey_host("https://no-pause.example.gov/council", 0.0)

    slept.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_caller_asking_a_pause_waits_it_after_another_callers_request_to_the_host():
    allowing = _rules("User-agent: *\nAllow: /\n")
    with patch.object(polite, "robots_of", new=AsyncMock(return_value=allowing)), patch.object(polite.asyncio, "sleep", new=AsyncMock()) as slept:
        await polite.obey_host("https://mixed-pause.example.gov/code", 1.0)
        await polite.obey_host("https://mixed-pause.example.gov/council", 0.0)
        slept.assert_not_awaited()
        await polite.obey_host("https://mixed-pause.example.gov/code", 1.0)

    assert 0.9 < slept.await_args.args[0] <= 1.0
