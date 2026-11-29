"""BE-MAIL-03: exponential backoff with jitter."""
import random
from datetime import timedelta

BASE = timedelta(seconds=30)
CAP = timedelta(hours=1)
MAX_ATTEMPTS = 10


def retry_delay(attempt: int, rng: random.Random, retry_after: float | None = None) -> timedelta:
    """Delay before the next try, after `attempt` failed attempts (1-based).

    30 s x 2^(attempt-1), capped at 1 h. Half the delay is fixed and half random, so
    retries spread out after an outage without ever retrying immediately. A provider
    Retry-After wins (still capped).
    """
    if retry_after is not None:
        return min(CAP, timedelta(seconds=max(0.0, retry_after)))
    full = min(CAP, BASE * 2 ** min(attempt - 1, 20))
    return full / 2 + (full / 2) * rng.random()
