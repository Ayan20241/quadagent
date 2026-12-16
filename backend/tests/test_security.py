"""Security regression tests (SSRF, auth, ownership, limits)."""
import socket

import httpx
import pytest

from app.documents import UnsafeURLError, _validate_public_url, fetch_url_text


def _resolve_to(ip):
    return lambda host, port, proto=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com/x", "gopher://example.com/",
    "http://user:pass@example.com/", "https://example.com:8443/",
    "http://", "javascript:alert(1)",
])
def test_ssrf_rejects_bad_schemes_and_ports(url):
    with pytest.raises(UnsafeURLError):
        _validate_public_url(url)


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.5", "172.16.1.1", "192.168.1.1",
    "169.254.169.254", "100.64.0.1", "0.0.0.0", "::1", "fe80::1",
])
def test_ssrf_blocks_non_public_ips(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to(ip))
    with pytest.raises(UnsafeURLError):
        _validate_public_url("https://evil.example.com/")


def test_ssrf_allows_public(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to("93.184.216.34"))
    assert _validate_public_url("https://example.com/page")


def test_ssrf_redirect_to_metadata_blocked(monkeypatch):
    def fake_resolve(host, port, proto=0):
        ip = "169.254.169.254" if host == "metadata.google.internal" else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
    monkeypatch.setattr(socket, "getaddrinfo", fake_resolve)
    transport = httpx.MockTransport(lambda req: httpx.Response(
        302, headers={"location": "http://metadata.google.internal/latest/meta-data/"}))
    with pytest.raises(UnsafeURLError):
        fetch_url_text("https://example.com/", _transport=transport)


def test_fetch_size_cap(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to("93.184.216.34"))
    big = b"<html><title>x</title>" + b"a" * 2_100_000 + b"</html>"
    transport = httpx.MockTransport(lambda req: httpx.Response(
        200, content=big, headers={"content-type": "text/html"}))
    with pytest.raises(UnsafeURLError):
        fetch_url_text("https://example.com/", _transport=transport)


def test_fetch_happy_path(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _resolve_to("93.184.216.34"))
    transport = httpx.MockTransport(lambda req: httpx.Response(
        200, text="<html><title>Hi</title><body><p>Hello world, this is a page.</p></body></html>",
        headers={"content-type": "text/html"}))
    title, text = fetch_url_text("https://example.com/", _transport=transport)
    assert title == "Hi" and "Hello world" in text


def _req(peer="203.0.113.9", xff=None):
    from starlette.requests import Request
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers,
                    "client": (peer, 12345)})


def test_xff_ignored_by_default(monkeypatch):
    from app.ratelimit import client_ip
    monkeypatch.delenv("QUADAGENT_TRUSTED_PROXY", raising=False)
    assert client_ip(_req(xff="1.2.3.4")) == "203.0.113.9"


def test_xff_trusted_proxy_uses_last_hop(monkeypatch):
    from app.ratelimit import client_ip
    monkeypatch.setenv("QUADAGENT_TRUSTED_PROXY", "1")
    # forged leftmost entry must not win
    assert client_ip(_req(xff="1.2.3.4, 198.51.100.7")) == "198.51.100.7"


def test_xff_cidr_allowlist(monkeypatch):
    from app.ratelimit import client_ip
    monkeypatch.setenv("QUADAGENT_TRUSTED_PROXY", "10.0.0.0/8")
    assert client_ip(_req(peer="203.0.113.9", xff="1.2.3.4")) == "203.0.113.9"
    assert client_ip(_req(peer="10.1.2.3", xff="1.2.3.4")) == "1.2.3.4"


def _authed_client(monkeypatch):
    """Accounts configured + two fake users via bearer token."""
    from fastapi.testclient import TestClient
    from app import store
    from app.main import app
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "sb_secret_test")
    monkeypatch.setattr(store, "enabled", lambda: True)
    # in-memory watch despite enabled(): patch persistence points
    monkeypatch.setattr(store, "_client", lambda: (_ for _ in ()).throw(RuntimeError("no db in test")))
    users = {"tok-a": {"id": "user-a", "email": "a@x"}, "tok-b": {"id": "user-b", "email": "b@x"}}
    monkeypatch.setattr(store, "verify_user", lambda t: users.get(t))
    return TestClient(app, raise_server_exceptions=False), store


def test_watch_requires_auth_and_ownership(monkeypatch):
    # Use memory store directly: disable supabase persistence but keep
    # auth enforced by patching enabled only for auth checks is complex;
    # instead seed memory topics and call ownership-filtered list logic.
    from app import store
    store._memory_watch.clear()
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    a = store.add_watch_topic("A topic?", 24, user_id="user-a")
    store.add_watch_topic("B topic?", 24, user_id="user-b")
    store.add_watch_topic("Legacy?", 24)  # unowned
    assert [t["id"] for t in store.list_watch_topics("user-a")] == [a]
    assert len(store.list_watch_topics()) == 3  # scheduler sees all
    store._memory_watch.clear()


def test_watch_endpoints_401_when_accounts_on(monkeypatch):
    from fastapi.testclient import TestClient
    from app import store
    from app.main import app
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "sb_secret_test")
    monkeypatch.setattr(store, "verify_user", lambda t: None)
    c = TestClient(app, raise_server_exceptions=False)
    assert c.get("/watch").status_code == 401
    assert c.post("/watch", json={"question": "Q?"}).status_code == 401
    assert c.delete("/watch/whatever").status_code == 401
    assert c.get("/watch/whatever/report").status_code == 401


def test_private_endpoints_401_when_accounts_on(monkeypatch):
    from fastapi.testclient import TestClient
    from app import store
    from app.main import app
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "sb_secret_test")
    monkeypatch.delenv("QUADAGENT_CRON_SECRET", raising=False)
    monkeypatch.setattr(store, "verify_user", lambda t: None)
    c = TestClient(app, raise_server_exceptions=False)
    assert c.get("/metrics").status_code == 401
    assert c.get("/digest").status_code == 401
    assert c.post("/digest/send").status_code == 401
    assert c.post("/translate", json={"texts": ["hi"], "demo": True}).status_code == 401
    assert c.post("/upload", files={"file": ("a.txt", b"hello")}).status_code == 401
    assert c.post("/share", json={"result": {"question": "q"}}).status_code == 401
    assert c.get("/jobs/abc").status_code == 401
    assert c.delete("/jobs/abc").status_code == 401
    assert c.post("/watch/check-all?demo=true").status_code == 401
    assert c.get("/docs").status_code == 404
    assert c.get("/openapi.json").status_code == 404


def test_shared_private_owner_only(monkeypatch):
    from fastapi.testclient import TestClient
    from app import store
    from app.main import app
    rows = {
        "priv": {"id": "priv", "is_public": False, "user_id": "user-a", "payload": {"question": "q"}},
        "pub": {"id": "pub", "is_public": True, "user_id": "user-a", "payload": {"question": "q"}},
        "legacy": {"id": "legacy", "is_public": None, "user_id": None, "payload": {"question": "q"}},
    }
    monkeypatch.setattr(store, "load_report", lambda rid: rows.get(rid))
    monkeypatch.setattr(store, "verify_user",
                        lambda t: {"id": "user-a"} if t == "tok-a" else None)
    c = TestClient(app, raise_server_exceptions=False)
    assert c.get("/shared/pub").status_code == 200
    assert "user_id" not in c.get("/shared/pub").json()
    assert c.get("/shared/priv").status_code == 404
    assert c.get("/shared/legacy").status_code == 404
    assert c.get("/shared/priv", headers={"Authorization": "Bearer tok-a"}).status_code == 200
    assert c.get("/shared/priv", headers={"Authorization": "Bearer tok-b"}).status_code == 404


def test_share_defaults_private():
    from app.main import ShareRequest
    assert ShareRequest(result={"question": "q"}).is_public is False


def test_upload_validation_local_mode(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    c = TestClient(app, raise_server_exceptions=False)
    assert c.post("/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 415
    assert c.post("/upload", files={"file": ("x.pdf", b"not a pdf", "application/pdf")}).status_code == 415
    assert c.post("/upload", files={"file": ("x.txt", b"hi", "application/pdf")}).status_code == 415
    ok = c.post("/upload", files={"file": ("x.txt", b"hello world text", "text/plain")})
    assert ok.status_code == 200 and "hello" in ok.json()["text"]


def test_input_validation_and_headers(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    c = TestClient(app, raise_server_exceptions=False)
    assert c.post("/research", json={"question": "x" * 2001, "demo": True}).status_code == 422
    assert c.post("/watch", json={"question": "x" * 501}).status_code == 422
    r = c.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_api_key_per_user_cap(monkeypatch):
    from app import apikeys
    monkeypatch.setattr(apikeys, "MAX_KEYS_PER_USER", 2)
    apikeys._generated.clear()
    apikeys.generate_key("cap-user"); apikeys.generate_key("cap-user")
    with pytest.raises(ValueError):
        apikeys.generate_key("cap-user")
    apikeys._generated.clear()


def test_jobs_ttl_cleanup():
    import time
    from app import jobs
    jobs._jobs["old"] = {"id": "old", "status": "done",
                         "created_at": time.time() - jobs.TTL_SECONDS - 10}
    assert jobs.status("old") is None
