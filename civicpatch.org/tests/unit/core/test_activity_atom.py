from datetime import UTC, datetime, timedelta
from xml.etree.ElementTree import Element, fromstring

import pytest

from core.activity_atom import ATOM_NAMESPACE, XHTML_NAMESPACE, render_activity_atom
from core.page_urls import jurisdiction_page_url
from schemas.activity import ActivityEntry, ActivityFeedLinks, ActivityKind, ActivityLine
from shared.utils.statuses import ActivityType

pytestmark = pytest.mark.unit

T0 = datetime(2026, 12, 6, 17, 0, tzinfo=UTC)
OCDID = "ocd-jurisdiction/country:us/state:vt/place:georgia/government"
ATOM = f"{{{ATOM_NAMESPACE}}}"
XHTML = f"{{{XHTML_NAMESPACE}}}"
COMMIT_URL = "https://github.com/civicpatch/open-data/pull/7"
FULL_NAME = "Georgia town, Vermont"
LINKS = ActivityFeedLinks(
    instance_url="https://civicpatch.org",
    feed_url="https://civicpatch.org/activities.xml",
    page_url="https://civicpatch.org/activities",
    stylesheet_urls=["/frontend/css/activity-feed.css"],
)


def _line(
    line_id: str,
    *,
    summary: str = "People scrape failed.",
    ended_minutes: int | None = None,
    jurisdiction_ocdid: str | None = OCDID,
    jurisdiction_name: str | None = FULL_NAME,
    pull_request_url: str | None = None,
    is_system: bool = False,
    entries: list[ActivityEntry] | None = None,
) -> ActivityLine:
    return ActivityLine(
        id=line_id,
        kind=ActivityKind.SCRAPES,
        summary=summary,
        jurisdiction_ocdid=jurisdiction_ocdid,
        jurisdiction_name=jurisdiction_name,
        jurisdiction_path=jurisdiction_ocdid,
        author_name="michelle",
        author_role="admins",
        is_system=is_system,
        started_at=T0,
        ended_at=None if ended_minutes is None else T0 + timedelta(minutes=ended_minutes),
        pull_request_url=pull_request_url,
        entries=entries or [],
    )


def _row(summary: str, changed_fields: list[str]) -> ActivityEntry:
    return ActivityEntry(
        id=summary,
        type=ActivityType.EDIT_PERSON,
        jurisdiction_ocdid=OCDID,
        jurisdiction_name="Georgia town",
        changeset_id="changeset-1",
        changes=None,
        author_name="michelle",
        author_role="admins",
        is_system=False,
        created_at=T0,
        summary=summary,
        changed_fields=changed_fields,
    )


def _content_text(entry: Element) -> str:
    return " ".join("".join(entry.find(f"{ATOM}content").itertext()).split())


def _feed(lines: list[ActivityLine]) -> Element:
    return fromstring(render_activity_atom(lines, LINKS, generated_at=T0 + timedelta(hours=1)))


def _entries(feed: Element) -> list[Element]:
    return feed.findall(f"{ATOM}entry")


def _content_links(entry: Element) -> list[tuple[str, str]]:
    return [(a.text or "", a.get("href", "")) for a in entry.iter(f"{XHTML}a")]


def test_an_entry_names_its_place_and_links_to_its_page():
    entry = _entries(_feed([_line("run-1")]))[0]

    assert entry.findtext(f"{ATOM}title") == "Georgia town, Vermont: People scrape failed."
    assert entry.find(f"{ATOM}link").get("href") == jurisdiction_page_url(LINKS.instance_url, OCDID)


def test_the_content_links_the_place_like_the_activities_page():
    entry = _entries(_feed([_line("run-1")]))[0]
    content = entry.find(f"{ATOM}content")

    assert content.get("type") == "xhtml"
    assert _content_text(entry) == f"scrapes Georgia town, Vermont People scrape failed. {OCDID}"
    assert _content_links(entry) == [(FULL_NAME, jurisdiction_page_url(LINKS.instance_url, OCDID))]


def test_a_published_line_links_its_commit():
    entry = _entries(_feed([_line("publish-1", summary="Published review", pull_request_url=COMMIT_URL)]))[0]

    assert _content_text(entry) == f"scrapes Georgia town, Vermont Published review commit {OCDID}"
    assert _content_links(entry)[1] == ("commit", COMMIT_URL)


def test_a_line_with_no_place_links_only_its_commit():
    line = _line("role-1", summary="Added role Mayor", jurisdiction_ocdid=None, jurisdiction_name=None, pull_request_url=COMMIT_URL)
    entry = _entries(_feed([line]))[0]

    assert _content_text(entry) == "scrapes Added role Mayor commit"
    assert _content_links(entry) == [("commit", COMMIT_URL)]


def test_a_line_with_no_jurisdiction_links_to_the_activities_page():
    entry = _entries(_feed([_line("role-1", summary="Added role Mayor", jurisdiction_ocdid=None, jurisdiction_name=None)]))[0]

    assert entry.findtext(f"{ATOM}title") == "Added role Mayor"
    assert entry.find(f"{ATOM}link").get("href") == LINKS.page_url


def test_a_line_that_changes_gets_a_new_id():
    started = _entries(_feed([_line("run-1")]))[0]
    finished = _entries(_feed([_line("run-1", ended_minutes=20)]))[0]

    assert started.findtext(f"{ATOM}id") != finished.findtext(f"{ATOM}id")
    assert finished.findtext(f"{ATOM}updated") == (T0 + timedelta(minutes=20)).isoformat()


def test_an_entry_names_its_author():
    entry = _entries(_feed([_line("edit-1")]))[0]

    assert entry.findtext(f"{ATOM}author/{ATOM}name") == "michelle"


def test_a_system_line_is_by_system():
    entry = _entries(_feed([_line("run-1", is_system=True)]))[0]

    assert entry.findtext(f"{ATOM}author/{ATOM}name") == "system"


def test_markup_in_a_summary_is_escaped():
    entry = _entries(_feed([_line("edit-1", summary="Edited <b>Jo & Al</b>")]))[0]

    assert entry.findtext(f"{ATOM}title") == "Georgia town, Vermont: Edited <b>Jo & Al</b>"


def test_the_feed_is_dated_by_its_newest_line():
    feed = _feed([_line("newer", ended_minutes=30), _line("older", ended_minutes=10)])

    assert feed.findtext(f"{ATOM}updated") == (T0 + timedelta(minutes=30)).isoformat()


def test_an_empty_feed_is_dated_when_it_was_made():
    feed = _feed([])

    assert _entries(feed) == []
    assert feed.findtext(f"{ATOM}updated") == (T0 + timedelta(hours=1)).isoformat()


def test_the_stylesheet_comes_before_the_feed():
    rendered = render_activity_atom([], LINKS, generated_at=T0)

    assert rendered.index('<?xml-stylesheet type="text/css" href="/frontend/css/activity-feed.css"?>') < rendered.index("<feed")


def test_a_publish_lists_its_rows_and_their_fields_like_the_activities_page():
    rows = [_row("Edited Jane Doe", ["email", "term end"]), _row("Added Sam Lee", [])]
    entry = _entries(_feed([_line("publish-1", summary="Published review", entries=rows)]))[0]

    assert _content_text(entry) == (
        f"scrapes Georgia town, Vermont Published review {OCDID} 2 changes Edited Jane Doe email, term end Added Sam Lee"
    )


def test_one_folded_row_is_one_change():
    entry = _entries(_feed([_line("publish-1", entries=[_row("Edited Jane Doe", [])])]))[0]

    assert entry.findtext(f"{ATOM}content/{XHTML}div/{XHTML}details/{XHTML}summary") == "1 change"


def test_the_jurisdiction_id_is_in_plain_text():
    entry = _entries(_feed([_line("run-1")]))[0]

    assert entry.findtext(f"{ATOM}content/{XHTML}div/{XHTML}code") == OCDID
