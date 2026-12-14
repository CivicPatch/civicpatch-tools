"""Invariant: a law is stored whole or not at all, so any part a run could not read puts the law before a reviewer."""

from typing import List, Optional

from shared.utils.run_reports import TriedUrl


def uncollected(law_url: str, unread: List[TriedUrl]) -> Optional[TriedUrl]:
    if not unread:
        return None
    return TriedUrl(url=law_url, reason=unread[0].reason)
