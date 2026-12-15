import random

RETRY_STATUSES = {429, 500, 502, 503, 504}


def backoff_delay(attempt: int, base: float, cap: float, rng: random.Random) -> float:
    """How long to wait before retry number `attempt` (0 = first retry)."""
    longest = min(cap, base * 2 ** attempt)
    return rng.uniform(0, longest)


def is_retryable(status: int) -> bool:
    """True if a response with this status code is worth trying again."""
    return status in RETRY_STATUSES