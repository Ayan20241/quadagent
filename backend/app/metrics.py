"""In-process observability: run counts, latency percentiles, verdict
distribution, cache/rate-limit counters, quota errors, uptime.
Process-local (resets on redeploy/sleep) — honest scope for free tier;
the /metrics shape mirrors what Prometheus would scrape later."""
import threading
import time
from collections import Counter, deque

_started = time.time()
_lock = threading.Lock()
_runs = Counter()               # mode -> count (live/demo/cached)
_latencies: deque = deque(maxlen=500)
_verdicts = Counter()
_quota_errors = 0
_errors = 0


def record_run(mode: str, seconds: float, verification=None, cached: bool = False):
    with _lock:
        _runs["cached" if cached else mode] += 1
        if not cached:
            _latencies.append(seconds)
        if verification is not None:
            _verdicts["supported"] += verification.supported
            _verdicts["unsupported"] += verification.unsupported
            _verdicts["contradicted"] += verification.contradicted
            _verdicts["needs_more_evidence"] += verification.needs_more_evidence
            _verdicts["dropped"] += verification.dropped


def record_error(quota: bool = False):
    global _quota_errors, _errors
    with _lock:
        _errors += 1
        if quota:
            _quota_errors += 1


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(pct / 100 * len(ordered)))
    return round(ordered[idx], 2)


def snapshot() -> dict:
    from app.cache import research_cache, search_cache
    from app.ratelimit import demo_limiter, live_limiter
    with _lock:
        lat = list(_latencies)
        return {
            "uptime_seconds": round(time.time() - _started),
            "runs": dict(_runs),
            "total_runs": sum(_runs.values()),
            "latency_seconds": {
                "avg": round(sum(lat) / len(lat), 2) if lat else 0.0,
                "p50": _percentile(lat, 50),
                "p95": _percentile(lat, 95),
                "samples": len(lat),
            },
            "verdicts": dict(_verdicts),
            "errors": _errors,
            "quota_errors": _quota_errors,
            "research_cache": research_cache.stats(),
            "search_cache": search_cache.stats(),
            "rate_limit_rejected": live_limiter.rejected + demo_limiter.rejected,
        }
