"""Elevation tests: semantic ranking, caching, rate limiting, metrics."""
from app.models import Source
from app.semantic import rank_sources, tokenize


def _src(title, content):
    return Source(id="", title=title, url=f"https://x/{title}", content=content)


def test_semantic_ranking_orders_by_relevance():
    sources = [
        _src("cooking", "Best pasta recipes with tomato basil and garlic sauce."),
        _src("upi", "UPI market share in India digital payments volume grew."),
        _src("cricket", "India cricket team wins the match with late wickets."),
    ]
    ranked = rank_sources(sources, ["What is UPI market share in India payments?"])
    assert ranked[0].title == "upi"
    assert ranked[0].relevance_score > ranked[-1].relevance_score
    assert all(0 <= s.relevance_score <= 100 for s in ranked)


def test_semantic_ranking_empty_and_stopwords():
    assert rank_sources([], ["anything"]) == []
    assert tokenize("What is the UPI share?") == ["upi", "share"]
    s = [_src("a", "alpha beta gamma")]
    assert rank_sources(s, [])[0].relevance_score == 0.0


def test_lru_cache_ttl_and_eviction():
    import time as _t
    from app.cache import LRUCache
    c = LRUCache(maxsize=2, ttl_seconds=0.05)
    c.set("a", 1); c.set("b", 2)
    assert c.get("a") == 1
    c.set("c", 3)  # evicts b (least recently used)
    assert c.get("b") is None
    _t.sleep(0.06)
    assert c.get("a") is None  # TTL expired
    assert 0 <= c.hit_rate <= 1


def test_cached_search_and_research_key():
    from app.cache import CachedSearch, LRUCache, research_key
    calls = {"n": 0}
    class Inner:
        def search(self, q, m):
            calls["n"] += 1
            return [{"title": "t", "url": "u", "content": "c"}]
    cs = CachedSearch(Inner(), LRUCache())
    assert cs.search("UPI share", 4) == cs.search("upi  share", 4)
    assert calls["n"] == 1
    assert research_key("UPI?", False, "", "", True) == research_key(" upi? ", False, "", "", True)
    assert research_key("UPI?", False, "", "", True) != research_key("UPI?", True, "", "", True)


def test_rate_limiter_sliding_window():
    from app.ratelimit import SlidingWindowLimiter
    lim = SlidingWindowLimiter(limit=2, window_seconds=60)
    assert lim.allow("1.2.3.4", now=1000)
    assert lim.allow("1.2.3.4", now=1001)
    assert not lim.allow("1.2.3.4", now=1002)  # over limit
    assert lim.allow("5.6.7.8", now=1002)  # other IP unaffected
    assert lim.allow("1.2.3.4", now=1061)  # window slid
    assert lim.rejected == 1


def test_rate_limit_endpoint_429(monkeypatch):
    from fastapi.testclient import TestClient
    from app import ratelimit
    from app.main import app
    monkeypatch.setattr(ratelimit, "demo_limiter",
                        ratelimit.SlidingWindowLimiter(1, 60))
    # main imported enforce_rate_limit by name; it reads module globals
    client = TestClient(app)
    body = {"question": "rate limit probe unique q", "demo": True}
    assert client.post("/research", json=body).status_code == 200
    # cache hit: free, does not consume rate budget
    assert client.post("/research", json=body).status_code == 200
    r = client.post("/research", json={**body, "question": "another unique probe"})
    assert r.status_code == 429
    assert "wait a minute" in r.json()["detail"]


def test_metrics_snapshot():
    from app import metrics
    from app.models import VerificationStats
    metrics.record_run("demo", 1.5, VerificationStats(supported=3, unsupported=1))
    metrics.record_run("demo", 0, cached=True)
    snap = metrics.snapshot()
    assert snap["total_runs"] >= 2
    assert snap["verdicts"]["supported"] >= 3
    assert snap["latency_seconds"]["p95"] >= snap["latency_seconds"]["p50"]
    assert "research_cache" in snap and "uptime_seconds" in snap


def test_supabase_new_key_format_headers():
    from app.store import auth_headers
    new = auth_headers("sb_secret_example")
    assert new["apikey"] == "sb_secret_example"
    assert "Authorization" not in new  # sb_ keys are not JWTs
    legacy = auth_headers("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.legacy")
    assert legacy["Authorization"].startswith("Bearer eyJ")
