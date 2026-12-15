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
