"""User documents as research sources: URL fetch, PDF/text extraction,
chunking. Document chunks enter the same source store as web results —
same IDs, same citation validation, same critic."""
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse

from app.models import Source
from app.scoring import score_source

MAX_DOC_CHARS = 120_000
CHUNK_CHARS = 1_400
MAX_CHUNKS = 8
MAX_PDF_PAGES = 60


def chunk_text(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()[:MAX_DOC_CHARS]
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text) and len(chunks) < MAX_CHUNKS:
        end = start + CHUNK_CHARS
        if end < len(text):
            cut = text.rfind(". ", start, end)
            if cut > start + 400:
                end = cut + 1
        chunks.append(text[start:end].strip())
        start = end
    return [c for c in chunks if len(c) > 40]


def document_sources(text: str, title: str, url: str = "") -> list[Source]:
    score, label, kind = score_source(url, title) if url else (70, "Good", "document")
    return [
        Source(
            id="",  # assigned by the graph when merged into the store
            title=f"{title} (part {i + 1})" if i else title,
            url=url or "document://upload",
            content=chunk,
            sub_question="user document",
            quality_score=score,
            quality_label=label,
            quality_kind=kind,
            source_type="document",
        )
        for i, chunk in enumerate(chunk_text(text))
    ]


MAX_FETCH_BYTES = 2_000_000
MAX_REDIRECTS = 5


class UnsafeURLError(ValueError):
    """URL rejected by SSRF policy (scheme/host/IP/port)."""


def _validate_public_url(url: str) -> str:
    """Only http/https to a public IP. Resolves the hostname and
    requires EVERY resolved address to be globally routable — blocks
    localhost, RFC1918, link-local (169.254.169.254 metadata), CGNAT,
    multicast, reserved and unspecified addresses, incl. DNS names
    that resolve inward. Known residual: DNS-rebinding TOCTOU between
    this check and connect (httpx re-resolves); mitigated by the
    redirect re-validation + no credentials/internal services expected
    on the free-tier host. Pinning validated IPs is future work."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError("Only http/https URLs are allowed.")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are not allowed.")
    host = parsed.hostname
    if not host:
        raise UnsafeURLError("URL has no host.")
    if parsed.port not in (None, 80, 443):
        raise UnsafeURLError("Only standard web ports (80/443) are allowed.")
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise UnsafeURLError("Could not resolve that host.")
    if not infos:
        raise UnsafeURLError("Could not resolve that host.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        # IPv4-mapped IPv6: judge the embedded IPv4 address.
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise UnsafeURLError("URL resolves to a non-public address.")
    return url


def fetch_url_text(url: str, _transport=None) -> tuple[str, str]:
    """Fetch a page and strip it to readable text. Returns (title, text).
    SSRF-hardened: every hop (initial + each redirect) is re-validated,
    redirects are followed manually (max 5), body is streamed with a
    hard byte cap, HTML/text content only."""
    import httpx

    current = _validate_public_url(url.strip())
    headers = {"User-Agent": "QuadAgent/1.0 (+https://quadagent.vercel.app)"}
    timeout = httpx.Timeout(15.0, connect=5.0)
    with httpx.Client(timeout=timeout, follow_redirects=False,
                      transport=_transport, headers=headers) as client:
        for _hop in range(MAX_REDIRECTS + 1):
            with client.stream("GET", current) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location", "")
                    if not location:
                        raise UnsafeURLError("Redirect without a destination.")
                    current = _validate_public_url(urljoin(current, location))
                    continue
                resp.raise_for_status()
                ctype = resp.headers.get("content-type", "").lower()
                if ctype and not any(t in ctype for t in
                                     ("text/html", "text/plain", "application/xhtml")):
                    raise UnsafeURLError("That URL is not a readable web page.")
                chunks, total = [], 0
                for chunk in resp.iter_bytes(65536):
                    total += len(chunk)
                    if total > MAX_FETCH_BYTES:
                        raise UnsafeURLError("Page too large to fetch.")
                    chunks.append(chunk)
                raw = b"".join(chunks)
                break
        else:
            raise UnsafeURLError("Too many redirects.")
    html = raw.decode("utf-8", errors="ignore")[:600_000]
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else current
    html = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    import html as html_lib

    return title[:140], html_lib.unescape(re.sub(r"\s+", " ", text)).strip()


def extract_pdf_text(data: bytes) -> str:
    from io import BytesIO

    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ValueError(f"PDF has too many pages (max {MAX_PDF_PAGES}).")
    pages, total = [], 0
    for page in reader.pages:
        text = page.extract_text() or ""
        total += len(text)
        if total > MAX_DOC_CHARS:
            pages.append(text[: MAX_DOC_CHARS - (total - len(text))])
            break
        pages.append(text)
    return "\n".join(pages).strip()[:MAX_DOC_CHARS]
