"""Free no-key retrieval connectors: Wikipedia + arXiv.
Routing: academic/research-y questions also query arXiv; encyclopedic
questions also query Wikipedia. Web (Tavily) always runs. Failures are
silent-empty — extra sources must never break a run."""
import re
import xml.etree.ElementTree as ET

_ACADEMIC = re.compile(r"\b(paper|study|research|arxiv|algorithm|model|neural|quantum|physics|biology|chemistry|theorem|dataset|benchmark)\b", re.I)
_ENCYCLOPEDIC = re.compile(r"\b(what is|who is|when was|where is|history|population|capital|founded|invented|definition)\b", re.I)

def route(query: str) -> list[str]:
    kinds = ["web"]
    if _ENCYCLOPEDIC.search(query): kinds.append("wikipedia")
    if _ACADEMIC.search(query): kinds.append("arxiv")
    return kinds

def wikipedia_search(query: str, max_results: int = 2) -> list[dict]:
    import httpx
    try:
        r = httpx.get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "list": "search", "srsearch": query,
            "format": "json", "srlimit": max_results},
            headers={"User-Agent": "QuadAgent/0.5 (research)"}, timeout=8)
        hits = r.json()["query"]["search"]
        out = []
        for h in hits:
            title = h["title"]
            r2 = httpx.get("https://en.wikipedia.org/w/api.php", params={
                "action": "query", "prop": "extracts", "explaintext": 1,
                "exintro": 1, "titles": title, "format": "json"},
                headers={"User-Agent": "QuadAgent/0.5 (research)"}, timeout=8)
            pages = r2.json()["query"]["pages"]
            extract = next(iter(pages.values())).get("extract", "")
            if extract:
                out.append({"title": f"{title} — Wikipedia",
                            "url": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
                            "content": extract[:2000], "source_type": "wikipedia"})
        return out
    except Exception:
        return []

def arxiv_search(query: str, max_results: int = 2) -> list[dict]:
    import httpx
    try:
        r = httpx.get("https://export.arxiv.org/api/query", params={
            "search_query": f"all:{query}", "max_results": max_results,
            "sortBy": "relevance"}, timeout=10)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        out = []
        for entry in ET.fromstring(r.text).findall("a:entry", ns):
            title = " ".join(entry.findtext("a:title", "", ns).split())
            summary = " ".join(entry.findtext("a:summary", "", ns).split())
            url = entry.findtext("a:id", "", ns)
            if title and summary:
                out.append({"title": f"{title} — arXiv", "url": url,
                            "content": summary[:2000], "source_type": "arxiv"})
        return out
    except Exception:
        return []

class MultiSourceSearch:
    """Wraps web search; adds routed Wikipedia/arXiv hits per query."""
    def __init__(self, inner):
        self._inner = inner
    def search(self, query: str, max_results: int) -> list[dict]:
        results = [dict(r, source_type=r.get("source_type", "web"))
                   for r in self._inner.search(query, max_results)]
        kinds = route(query)
        if "wikipedia" in kinds:
            results += wikipedia_search(query, 2)
        if "arxiv" in kinds:
            results += arxiv_search(query, 2)
        return results
