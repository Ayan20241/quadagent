"""Web search. Tavily live; deterministic fake for demo mode + tests."""
from typing import Protocol


class SearchProvider(Protocol):
    def search(self, query: str, max_results: int) -> list[dict]: ...


class TavilySearch:
    def __init__(self, api_key: str):
        from tavily import TavilyClient

        self._client = TavilyClient(api_key=api_key)

    def search(self, query: str, max_results: int) -> list[dict]:
        resp = self._client.search(
            query=query, max_results=max_results, search_depth="basic"
        )
        return [
            {
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "content": r.get("content", ""),
            }
            for r in resp.get("results", [])
        ]


_DEMO_SOURCES = [
    {
        "title": "NPCI UPI Monthly Statistics",
        "url": "https://example.org/npci-upi-stats",
        "content": (
            "According to NPCI data, UPI processed 16.7 billion transactions "
            "in October 2026, a new monthly record. UPI accounts for the "
            "majority of digital payment volume in India."
        ),
    },
    {
        "title": "UPI Goes Global",
        "url": "https://example.org/upi-global",
        "content": (
            "UPI acceptance has expanded to seven countries outside India, "
            "including the UAE, Singapore and France, through partnerships "
            "with local payment networks."
        ),
    },
]


class FakeSearch:
    def search(self, query: str, max_results: int) -> list[dict]:
        return _DEMO_SOURCES[:max_results]


class CountingSearch:
    """Wraps a provider and counts searches for run stats."""

    def __init__(self, inner):
        self._inner = inner
        self.searches = 0

    def search(self, query: str, max_results: int) -> list[dict]:
        self.searches += 1
        return self._inner.search(query, max_results)
