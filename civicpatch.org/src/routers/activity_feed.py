"""The public Atom feed of activity."""

from datetime import datetime, timezone

import database.activity_lines as activity_lines_db
from core.activity_atom import render_activity_atom
from core.activity_feed import activity_types_for, fold_lines
from environment import instance_url
from fastapi import APIRouter, Response
from lib.person_field_labels import read_person_field_labels
from routers.frontend import ACTIVITIES_PATH, ACTIVITY_FEED_PATH
from schemas.activity import ActivityFeedLinks, ActivityKind, ActivityWho

# Browsers skip the stylesheet for application/atom+xml: Chrome shows text, Firefox downloads.
FEED_MEDIA_TYPE = "application/xml"
FEED_SIZE = 50
# fonts.css and tokens.css carry the site's font.
STYLESHEET_URLS = [
    "/frontend/css/fonts.css",
    "/frontend/css/tokens.css",
    "/frontend/css/activity-feed.css",
]


def get_router() -> APIRouter:
    router = APIRouter()

    @router.get(ACTIVITY_FEED_PATH, include_in_schema=False)
    async def get_activity_feed() -> Response:
        page = await activity_lines_db.get_activity_lines(
            ActivityWho.EVERYONE,
            activity_types_for(list(ActivityKind)),
            include_runs=True,
            limit=FEED_SIZE,
            offset=0,
        )
        site = instance_url().rstrip("/")
        links = ActivityFeedLinks(
            instance_url=site,
            feed_url=f"{site}{ACTIVITY_FEED_PATH}",
            page_url=f"{site}{ACTIVITIES_PATH}",
            stylesheet_urls=STYLESHEET_URLS,
        )
        atom = render_activity_atom(fold_lines(page, read_person_field_labels()), links, datetime.now(timezone.utc))
        return Response(atom, media_type=FEED_MEDIA_TYPE)

    return router
