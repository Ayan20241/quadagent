from app.multisource import route, MultiSourceSearch
def test_routing():
    assert "wikipedia" in route("What is the population of Mumbai?")
    assert "arxiv" in route("Latest research paper on neural model benchmarks")
    assert route("UPI market share India") == ["web"]
def test_wrapper_tags_web(monkeypatch):
    import app.multisource as ms
    monkeypatch.setattr(ms, "wikipedia_search", lambda q, n=2: [{"title":"W","url":"https://w","content":"c","source_type":"wikipedia"}])
    class Inner:
        def search(self,q,n): return [{"title":"T","url":"https://t","content":"c"}]
    out=MultiSourceSearch(Inner()).search("What is gravity?",3)
    assert {r["source_type"] for r in out}=={"web","wikipedia"}
