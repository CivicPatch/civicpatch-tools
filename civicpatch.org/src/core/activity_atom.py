"""Activity lines as an Atom feed."""

from datetime import datetime
from xml.etree.ElementTree import Element, SubElement, tostring

from schemas.activity import ActivityFeedLinks, ActivityLine, ActivityWho

from core.page_urls import jurisdiction_page_url

ATOM_NAMESPACE = "http://www.w3.org/2005/Atom"
XHTML_NAMESPACE = "http://www.w3.org/1999/xhtml"
COMMIT_LINK_TEXT = "commit"
FEED_TITLE = "CivicPatch activity"
FEED_AUTHOR = "CivicPatch"


def line_time(line: ActivityLine) -> datetime:
    """When a line last changed. A run still going has only its start."""
    return line.ended_at or line.started_at


def entry_title(line: ActivityLine) -> str:
    if not line.jurisdiction_name:
        return line.summary
    return f"{line.jurisdiction_name}: {line.summary}"


def entry_author(line: ActivityLine) -> str:
    # Plain text: profile pages are admin only.
    if line.is_system or line.author_name is None:
        return ActivityWho.SYSTEM.value
    return line.author_name


def entry_link(line: ActivityLine, links: ActivityFeedLinks) -> str:
    # Role and config changes have no jurisdiction.
    if not line.jurisdiction_ocdid:
        return links.page_url
    return jurisdiction_page_url(links.instance_url, line.jurisdiction_ocdid)


def entry_id(line: ActivityLine, links: ActivityFeedLinks) -> str:
    # Includes the time, so a reader shows an updated line again.
    return f"{links.page_url}#{line.id}@{line_time(line).isoformat()}"


def _part(parent: Element, tag: str, text: str, **attributes: str) -> Element:
    # The trailing space keeps words apart in a reader that drops the markup.
    part = SubElement(parent, tag, attributes)
    part.text = text
    part.tail = " "
    return part


def _changes(line: ActivityLine) -> Element:
    """The rows a line folds, closed until opened, as `/activities` shows them."""
    details = Element("details")
    count = len(line.entries)
    _part(details, "summary", f"{count} {'change' if count == 1 else 'changes'}")
    items = SubElement(details, "ul")
    for entry in line.entries:
        item = SubElement(items, "li")
        _part(item, "span", entry.summary)
        if entry.changed_fields:
            _part(item, "span", ", ".join(entry.changed_fields))
    return details


def entry_content(line: ActivityLine, links: ActivityFeedLinks) -> Element:
    """The line as `/activities` shows it, in XHTML so the links work in a browser."""
    content = Element("content", type="xhtml")
    div = SubElement(content, "div", xmlns=XHTML_NAMESPACE)
    _part(div, "span", line.kind.value)
    if line.jurisdiction_name and line.jurisdiction_ocdid:
        _part(div, "a", line.jurisdiction_name, href=entry_link(line, links))
    elif line.jurisdiction_name:
        _part(div, "span", line.jurisdiction_name)
    _part(div, "span", line.summary)
    if line.pull_request_url:
        _part(div, "a", COMMIT_LINK_TEXT, href=line.pull_request_url)
    if line.jurisdiction_ocdid:
        _part(div, "code", line.jurisdiction_ocdid)
    if line.entries:
        div.append(_changes(line))
    return content


def _entry(line: ActivityLine, links: ActivityFeedLinks) -> Element:
    entry = Element("entry")
    SubElement(entry, "id").text = entry_id(line, links)
    SubElement(entry, "title").text = entry_title(line)
    entry.append(entry_content(line, links))
    SubElement(SubElement(entry, "author"), "name").text = entry_author(line)
    SubElement(entry, "updated").text = line_time(line).isoformat()
    SubElement(entry, "published").text = line.started_at.isoformat()
    SubElement(entry, "link", rel="alternate", href=entry_link(line, links))
    return entry


def render_activity_atom(lines: list[ActivityLine], links: ActivityFeedLinks, generated_at: datetime) -> str:
    """`lines` come newest first. An empty feed is dated `generated_at`."""
    updated = line_time(lines[0]) if lines else generated_at
    feed = Element("feed", xmlns=ATOM_NAMESPACE)
    SubElement(feed, "id").text = links.feed_url
    SubElement(feed, "title").text = FEED_TITLE
    SubElement(feed, "updated").text = updated.isoformat()
    SubElement(SubElement(feed, "author"), "name").text = FEED_AUTHOR
    SubElement(feed, "link", rel="self", href=links.feed_url)
    SubElement(feed, "link", rel="alternate", href=links.page_url)
    feed.extend(_entry(line, links) for line in lines)

    stylesheets = "".join(
        f'<?xml-stylesheet type="text/css" href="{url}"?>\n' for url in links.stylesheet_urls
    )
    return f'<?xml version="1.0" encoding="utf-8"?>\n{stylesheets}{tostring(feed, encoding="unicode")}'
