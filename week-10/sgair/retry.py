import math
import random
import time
from collections.abc import Callable

import httpx

RETRY_STATUSES = {429, 500, 502, 503, 504}
READ_TIMEOUT = 10.0


def backoff_delay(attempt: int, base: float, cap: float, rng: random.Random) -> float:
    """How long to wait before retry number `attempt` (0 = first retry)."""
    longest = min(cap, base * 2**attempt)
    return rng.uniform(0, longest)


def is_retryable(status: int) -> bool:
    """True if a response with this status code is worth trying again."""
    return status in RETRY_STATUSES


def retry_after(value: str | None, cap: float) -> float | None:
    """Seconds the server asked us to wait, capped. None if there is no usable header."""
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    if seconds < 0 or not math.isfinite(seconds):
        return None
    return min(seconds, cap)


def call_with_retry(
    send: Callable[[], httpx.Response],
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    rng: random.Random | None = None,
    log: Callable[[str], None] | None = None,
    max_attempts: int = 4,
    deadline: float = 20.0,
) -> httpx.Response:
    """Call send() until it works, a non-retryable answer comes, or we give up."""
    rng = rng or random.Random()
    start = clock()
    response = None
    for attempt in range(max_attempts):
        if clock() - start + READ_TIMEOUT > deadline:
            break
        try:
            response = send()
        except httpx.TimeoutException:
            response = None
        if response is not None and not is_retryable(response.status_code):
            return response
        if attempt == max_attempts - 1:
            break
        wait = (
            retry_after(response.headers.get("Retry-After"), 8.0)
            if response is not None and response.status_code in (429, 503)
            else None
        )
        if wait is None:
            wait = backoff_delay(attempt, 0.5, 8.0, rng)
        if clock() - start + wait > deadline:
            break
        if log:
            log(f"attempt {attempt + 1} failed, waiting {wait:.2f}s")
        sleep(wait)

    if response is None:
        raise httpx.TimeoutException("gave up after repeated timeouts")
    return response
