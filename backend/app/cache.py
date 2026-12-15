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
                 web_search: bool) -> str:
    doc_hash = hashlib.sha256((doc_text or doc_url or "").encode()).hexdigest()[:16]
    norm = " ".join(question.lower().split())
    return f"{norm}|demo={demo}|doc={doc_hash}|web={web_search}"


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
