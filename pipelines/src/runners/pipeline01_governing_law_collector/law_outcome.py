"""Whether a law a run tried needs a reviewer: a law with nothing stored does, and so does one a host kept the run
out of; a part that failed beside stored ones does not, since its url is the publisher's and the next run tries it."""

from typing import List, Optional

from shared.utils.run_reports import BLOCKED_REASONS, TriedUrl


def uncollected(law_url: str, stored_ids: List[str], unread: List[TriedUrl]) -> Optional[TriedUrl]:
    """`unread` is never empty when nothing is stored: every part is either stored or unread."""
    for tried in unread:
        if tried.reason in BLOCKED_REASONS:
            return TriedUrl(url=law_url, reason=tried.reason)
    if stored_ids:
        return None
    return TriedUrl(url=law_url, reason=unread[0].reason)
