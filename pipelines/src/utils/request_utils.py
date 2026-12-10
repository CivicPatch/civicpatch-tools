import asyncio
import inspect
import random
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Awaitable, Callable, TypeVar, cast

import requests

BASE_SLEEP = 2
RETRY_AFTER_HEADER = "Retry-After"
DEFAULT_MAX_RETRIES = 5

T = TypeVar("T")


def _retry_after_seconds(e: Exception) -> float | None:
    """Returns the Retry-After value from a 429 HTTPError, or None."""
    if (
        isinstance(e, requests.HTTPError)
        and e.response is not None
        and e.response.status_code == 429
    ):
        retry_after = e.response.headers.get(RETRY_AFTER_HEADER)
        if retry_after is not None:
            seconds = retry_after_seconds(retry_after, datetime.now(timezone.utc))
            if seconds is not None:
                return seconds
        return 60.0  # conservative fallback if header is missing
    return None


def retry_after_seconds(retry_after: str, now: datetime) -> float | None:
    """`Retry-After` is a count of seconds or an HTTP date (RFC 9110, 10.2.3); None when it is neither."""
    value = retry_after.strip()
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        return None
    return max((when - now).total_seconds(), 0.0)


async def with_retry(
    logger: Any,
    func: Callable[..., Awaitable[T]],
    *args: Any,
    max_retries: int = DEFAULT_MAX_RETRIES,
    not_retried: tuple[type[Exception], ...] = (),
    **kwargs: Any,
) -> T:
    """
    Execute a function with retry logic. Supports both sync and async functions.

    Returns:
        The result of the function if successful.

    Raises:
        The last exception encountered if all retries fail.
    """
    retry_attempts = 0

    while retry_attempts <= max_retries:
        try:
            result = func(*args, **kwargs)
            if inspect.isawaitable(result):
                return cast(T, await result)
            else:
                return cast(T, result)
        except Exception as e:
            if isinstance(e, not_retried):
                raise
            if (
                isinstance(e, requests.HTTPError)
                and e.response is not None
                and e.response.status_code == 404
            ):
                raise e
            if retry_attempts < max_retries:
                retry_after = _retry_after_seconds(e)
                if retry_after is not None:
                    sleep_time = retry_after + random.uniform(0, 2)
                    logger.warning(
                        f"Rate limited (429) - Retrying in {sleep_time:.2f}s... (Attempt #{retry_attempts + 1})"
                    )
                else:
                    sleep_time = BASE_SLEEP**retry_attempts + random.uniform(0, 1)
                    logger.warning(
                        f"{e} - Retrying in {sleep_time:.2f} seconds... (Attempt #{retry_attempts + 1})"
                    )
                await asyncio.sleep(sleep_time)
                retry_attempts += 1
            else:
                raise e
    raise RuntimeError("unreachable — with_retry always returns or raises")
