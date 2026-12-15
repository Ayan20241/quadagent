"""Source quality scoring — pure code, no LLM.

Scores 0-100 from domain type, known-authority domains, recency hints in
the URL/title, and https. Shown to users as a trust signal; it does NOT
change critic verdicts (evidence quality informs, entailment decides).
"""
import re
from urllib.parse import urlparse

# Well-known high-authority domains (news wires, official stats, reference).
_AUTHORITY = {
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "nature.com",
    "science.org", "who.int", "worldbank.org", "imf.org", "oecd.org",
    "un.org", "wikipedia.org", "economictimes.indiatimes.com",
    "thehindu.com", "indianexpress.com", "livemint.com", "ndtv.com",
    "ibef.org", "newsonair.gov.in", "ddindia.co.in", "pib.gov.in",
    "rbi.org.in", "npci.org.in", "mospi.gov.in",
}
_LOW = {"medium.com", "substack.com", "quora.com", "reddit.com",
        "blogspot.com", "wordpress.com", "linkedin.com", "x.com",
        "twitter.com", "facebook.com"}


def _host(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def score_source(url: str, title: str = "") -> tuple[int, str, str]:
    """Return (score 0-100, label, kind)."""
    host = _host(url)
    if not host:
        return 30, "Unknown", "document"
    score = 50
    kind = "web"
    if host.endswith((".gov", ".gov.in", ".nic.in", ".mil")) or ".gov." in host:
        score, kind = 92, "government"
    elif host.endswith((".edu", ".ac.in", ".ac.uk")) or ".edu." in host:
        score, kind = 88, "academic"
    elif host in _AUTHORITY or any(host.endswith("." + d) for d in _AUTHORITY):
        score, kind = 85, "authority"
    elif host in _LOW or any(host.endswith("." + d) for d in _LOW):
        score, kind = 38, "social/blog"
    elif any(w in host for w in ("news", "times", "journal", "post", "herald", "tribune")):
        score, kind = 72, "news"
    elif host.endswith((".org", ".org.in")):
        score, kind = 68, "organization"
    elif host.endswith(".com"):
        score, kind = 58, "company"
    if url.startswith("https://"):
        score += 3
    # Recency hint: a recent year in URL/title suggests fresh reporting.
    years = [int(y) for y in re.findall(r"20(2[3-9]|3\d)", url + " " + title)]
    if years:
        score += 4
    score = max(5, min(98, score))
    label = (
        "High" if score >= 80 else
        "Good" if score >= 65 else
        "Moderate" if score >= 50 else
        "Low"
    )
    return score, label, kind
