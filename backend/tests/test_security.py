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
