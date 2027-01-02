"""Bounded retries for transient external API failures."""

import logging
from collections.abc import Callable
from typing import TypeVar

from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)
T = TypeVar("T")

TRANSIENT_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}
TRANSIENT_ERROR_NAMES = {
    "networkerror",
    "ratelimiterror",
    "resourceexhausted",
    "serviceunavailable",
    "deadlineexceeded",
}


def is_transient_error(error: BaseException) -> bool:
    """Recognize timeouts, connection failures, rate limits, and server errors."""
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True

    if type(error).__name__.lower() in TRANSIENT_ERROR_NAMES:
        return True

    for name in ("status_code", "status", "code"):
        value = getattr(error, name, None)
        if callable(value):
            try:
                value = value()
            except Exception:
                continue
        try:
            if int(value) in TRANSIENT_HTTP_STATUSES:
                return True
        except (TypeError, ValueError):
            pass

    message = str(error).lower()
    return any(marker in message for marker in (
        "rate limit", "too many requests", "timed out", "timeout", "temporarily unavailable",
        "connection reset", "connection aborted", "service unavailable", "http 429", "http 5",
    ))


def _log_retry(retry_state) -> None:
    error = retry_state.outcome.exception()
    logger.warning(
        "Transient external request failure (%s); retry %d/%d in %.1fs",
        type(error).__name__,
        retry_state.attempt_number,
        retry_state.retry_object.stop.max_attempt_number,
        retry_state.next_action.sleep,
    )


@retry(
    retry=retry_if_exception(is_transient_error),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=1, max=20),
    before_sleep=_log_retry,
    reraise=True,
)
def call_with_retry(function: Callable[..., T], *args, **kwargs) -> T:
    """Call ``function`` up to four times with exponential backoff on transient errors."""
    return function(*args, **kwargs)
