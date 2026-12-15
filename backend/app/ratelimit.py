"""Per-IP sliding-window rate limiting (abuse + quota protection).
In-memory, single-instance — same documented tradeoff as the cache.
Live research burns scarce free-tier quota, so it gets the tightest
limit; demo mode is cheap and gets a generous one."""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit, self.window = limit, window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()
        self.rejected = 0

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                self.rejected += 1
                return False
            hits.append(now)
            return True


# Env-configurable: requests per minute per IP.
live_limiter = SlidingWindowLimiter(
    int(os.getenv("QUADAGENT_RATE_LIMIT_LIVE", "6")), 60)
demo_limiter = SlidingWindowLimiter(
    int(os.getenv("QUADAGENT_RATE_LIMIT_DEMO", "30")), 60)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request, demo: bool) -> None:
    limiter = demo_limiter if demo else live_limiter
    if not limiter.allow(client_ip(request)):
        raise HTTPException(
            429,
            "Too many research requests from your connection. "
            "Please wait a minute and try again — this protects the "
            "shared free-tier quota for everyone.",
        )
