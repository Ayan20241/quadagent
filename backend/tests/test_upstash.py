from app.cache import UpstashCache
def test_disabled_without_env(monkeypatch):
    monkeypatch.delenv("UPSTASH_REDIS_REST_URL", raising=False)
    monkeypatch.delenv("UPSTASH_REDIS_REST_TOKEN", raising=False)
    c=UpstashCache(); assert not c.enabled
    assert c.get_json("k") is None; c.set_json("k", {"a":1})  # no-op, no raise
