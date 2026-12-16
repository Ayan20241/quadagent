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


def _trusted_proxy(peer: str) -> bool:
    """X-Forwarded-For is attacker-controlled unless the direct peer is
    a proxy we trust. QUADAGENT_TRUSTED_PROXY: unset/0 = never trust
    XFF (default, safe); "1"/"true" = trust XFF from any peer (set this
    ONLY behind a proxy that overwrites/appends XFF itself, e.g.
    Render — clients cannot reach the app directly there); or a
    comma list of proxy IPs/CIDRs the direct peer must match."""
    setting = os.getenv("QUADAGENT_TRUSTED_PROXY", "").strip()
    if not setting or setting in ("0", "false"):
        return False
    if setting in ("1", "true"):
        return True
    import ipaddress
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return False
    for entry in setting.split(","):
        entry = entry.strip()
        try:
            if "/" in entry:
                if peer_ip in ipaddress.ip_network(entry, strict=False):
                    return True
            elif peer_ip == ipaddress.ip_address(entry):
                return True
        except ValueError:
            continue
    return False


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if _trusted_proxy(peer):
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            # Rightmost entries are appended by trusted proxies; the
            # leftmost may be client-forged even behind one proxy hop.
            # With a single trusted proxy the last entry is the client
            # as seen by that proxy.
            return forwarded.split(",")[-1].strip() or peer
    return peer


_named: dict[str, SlidingWindowLimiter] = {}


def enforce_named_limit(request: Request, name: str, limit: int,
                        window: float = 60.0, key: str = "") -> None:
    """Per-endpoint limiter (translate/upload/share/...). Keyed by
    client IP, or by `key` (e.g. user id) when provided."""
    limiter = _named.get(name)
    if limiter is None:
        limiter = _named[name] = SlidingWindowLimiter(limit, window)
    if not limiter.allow(key or client_ip(request)):
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")


def enforce_rate_limit(request: Request, demo: bool) -> None:
    limiter = demo_limiter if demo else live_limiter
    if not limiter.allow(client_ip(request)):
        raise HTTPException(
            429,
            "Too many research requests from your connection. "
            "Please wait a minute and try again — this protects the "
            "shared free-tier quota for everyone.",
        )
