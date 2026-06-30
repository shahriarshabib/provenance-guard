"""Simple in-memory sliding-window rate limiter.

Limits are documented (with reasoning) in README.md under "Rate Limiting".
Keyed by client IP. Not distributed-safe (fine for a single-process
assignment deployment) -- swap for Redis in production.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

# A real creator submitting drafts/revisions rarely posts more than a
# handful of pieces per minute; an adversary scripting abuse would try to
# fire many requests rapidly. We allow short bursts but cap sustained use.
PER_MINUTE_LIMIT = 10
PER_DAY_LIMIT = 200

_minute_hits: dict[str, deque] = defaultdict(deque)
_day_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: float, scope: str):
        self.retry_after = retry_after
        self.scope = scope
        super().__init__(f"rate limit exceeded ({scope})")


def check_rate_limit(key: str) -> None:
    now = time.time()
    with _lock:
        minute_q = _minute_hits[key]
        while minute_q and now - minute_q[0] > 60:
            minute_q.popleft()
        if len(minute_q) >= PER_MINUTE_LIMIT:
            retry_after = 60 - (now - minute_q[0])
            raise RateLimitExceeded(retry_after, "per-minute")

        day_q = _day_hits[key]
        while day_q and now - day_q[0] > 86400:
            day_q.popleft()
        if len(day_q) >= PER_DAY_LIMIT:
            retry_after = 86400 - (now - day_q[0])
            raise RateLimitExceeded(retry_after, "per-day")

        minute_q.append(now)
        day_q.append(now)
