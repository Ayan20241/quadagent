"""In-memory LRU+TTL caches. Zero-cost, single-instance (Render free).
Identical research questions and repeated sub-question searches are the
two quota burners; both are cached. Cache is process-local by design —
documented tradeoff vs Redis (paid/always-on) at this scale."""
import hashlib
import os
import threading
import time
from collections import OrderedDict


class LRUCache:
    def __init__(self, maxsize: int = 128, ttl_seconds: float = 3600):
        self.maxsize, self.ttl = maxsize, ttl_seconds
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    def get(self, key: str):
        with self._lock:
            item = self._data.get(key)
            if item is None:
                self.misses += 1
                return None
            value, expires = item
            if time.time() > expires:
                del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return value

    def set(self, key: str, value) -> None:
        with self._lock:
            self._data[key] = (value, time.time() + self.ttl)
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return round(self.hits / total, 3) if total else 0.0

    def stats(self) -> dict:
        return {"size": len(self._data), "hits": self.hits,
                "misses": self.misses, "hit_rate": self.hit_rate}


research_cache = LRUCache(
    maxsize=int(os.getenv("QUADAGENT_CACHE_SIZE", "128")),
    ttl_seconds=float(os.getenv("QUADAGENT_CACHE_TTL", "3600")),
)
search_cache = LRUCache(
    maxsize=int(os.getenv("QUADAGENT_SEARCH_CACHE_SIZE", "512")),
    ttl_seconds=float(os.getenv("QUADAGENT_SEARCH_CACHE_TTL", "1800")),
)


def research_key(question: str, demo: bool, doc_text: str, doc_url: str,
                 web_search: bool, deep: bool = False) -> str:
    doc_hash = hashlib.sha256((doc_text or doc_url or "").encode()).hexdigest()[:16]
    norm = " ".join(question.lower().split())
    return f"{norm}|demo={demo}|doc={doc_hash}|web={web_search}|deep={deep}"


class CachedSearch:
    """Search provider wrapper: per-sub-question result cache."""

    def __init__(self, inner, cache: LRUCache = search_cache):
        self._inner, self._cache = inner, cache

    def search(self, query: str, max_results: int) -> list[dict]:
        key = f"{' '.join(query.lower().split())}|{max_results}"
        hit = self._cache.get(key)
        if hit is not None:
            return [dict(h) for h in hit]
        results = self._inner.search(query, max_results)
        self._cache.set(key, [dict(h) for h in results])
        return results


class UpstashCache:
    """Redis-backed cache via Upstash REST (free tier), env-gated:
    UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN. JSON values only.
    Falls back silently to in-memory when unset or unreachable."""
    def __init__(self, ttl_seconds: float = 3600):
        self.ttl = int(ttl_seconds)
        self.url = os.getenv("UPSTASH_REDIS_REST_URL", "").rstrip("/")
        self.token = os.getenv("UPSTASH_REDIS_REST_TOKEN", "")
        self.hits = self.misses = 0
    @property
    def enabled(self) -> bool:
        return bool(self.url and self.token)
    def _cmd(self, *args):
        import httpx
        resp = httpx.post(self.url, json=list(args),
                          headers={"Authorization": f"Bearer {self.token}"}, timeout=5)
        resp.raise_for_status()
        return resp.json().get("result")
    def get_json(self, key: str):
        if not self.enabled:
            return None
        try:
            import json
            raw = self._cmd("GET", f"qa:{key}")
            if raw is None:
                self.misses += 1; return None
            self.hits += 1; return json.loads(raw)
        except Exception:
            return None
    def set_json(self, key: str, value) -> None:
        if not self.enabled:
            return
        try:
            import json
            self._cmd("SET", f"qa:{key}", json.dumps(value), "EX", self.ttl)
        except Exception:
            pass
    def stats(self) -> dict:
        total = self.hits + self.misses
        return {"enabled": self.enabled, "hits": self.hits, "misses": self.misses,
                "hit_rate": round(self.hits / total, 3) if total else 0.0}

upstash_cache = UpstashCache(ttl_seconds=float(os.getenv("QUADAGENT_CACHE_TTL", "3600")))
