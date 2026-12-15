"""User documents as research sources: URL fetch, PDF/text extraction,
chunking. Document chunks enter the same source store as web results —
same IDs, same citation validation, same critic."""
import re

from app.models import Source
from app.scoring import score_source

MAX_DOC_CHARS = 120_000
CHUNK_CHARS = 1_400
MAX_CHUNKS = 8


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


def fetch_url_text(url: str) -> tuple[str, str]:
    """Fetch a page and strip it to readable text. Returns (title, text)."""
    import httpx

    resp = httpx.get(
        url,
        timeout=20,
        follow_redirects=True,
        headers={"User-Agent": "QuadAgent/1.0 (+https://quadagent.vercel.app)"},
    )
    resp.raise_for_status()
    html = resp.text[:600_000]
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else url
    html = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    import html as html_lib

    return title[:140], html_lib.unescape(re.sub(r"\s+", " ", text)).strip()


def extract_pdf_text(data: bytes) -> str:
    from io import BytesIO

    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    pages = []
    for page in reader.pages[:60]:
        pages.append(page.extract_text() or "")
    return "\n".join(pages).strip()
