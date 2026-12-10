from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from utils.request_utils import retry_after_seconds, with_retry

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_a_named_error_is_raised_without_a_retry():
    call = AsyncMock(side_effect=KeyError("no answer"))

    with pytest.raises(KeyError):
        await with_retry(MagicMock(), call, not_retried=(KeyError,))

    assert call.await_count == 1


@pytest.mark.asyncio
async def test_any_other_error_is_still_retried(monkeypatch):
    monkeypatch.setattr("utils.request_utils.asyncio.sleep", AsyncMock())
    call = AsyncMock(side_effect=[ConnectionError("502"), "answer"])

    assert await with_retry(MagicMock(), call, not_retried=(KeyError,)) == "answer"


@pytest.mark.parametrize(
    "header,seconds",
    [("5", 5.0), (" 5 ", 5.0), ("Wed, 09 Dec 2026 12:00:10 GMT", 10.0), ("Wed, 09 Dec 2026 11:59:00 GMT", 0.0), ("soon", None), ("\u00b2", None)],
)
def test_retry_after_is_read_as_seconds_or_an_http_date(header: str, seconds: float | None):
    assert retry_after_seconds(header, datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)) == seconds
