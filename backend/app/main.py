"""QuadAgent API: health, research, and streaming research (SSE) for the
live Agent Room. Without API keys everything runs in demo mode."""
import json
import logging
import os
import time

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.cache import CachedSearch, research_cache, research_key
from app.config import settings
from app.apikeys import require_api_key
from app.followup import answer_followup
from app.graph import run_research, stream_research
from app.llm import FakeLLM, GroqLLM
from app import metrics
from app.auth import optional_user, require_cron_or_user, require_user
from app.ratelimit import enforce_named_limit, enforce_rate_limit
from app.models import Claim, ResearchResult, Source
from app.search import FakeSearch, TavilySearch

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("quadagent")

# API docs (/docs, /openapi.json) are OFF unless explicitly enabled —
# they enumerate every endpoint for attackers. Local dev:
# QUADAGENT_ENABLE_DOCS=1. Never enable on Render.
_docs = os.getenv("QUADAGENT_ENABLE_DOCS") == "1"
app = FastAPI(title="QuadAgent", version="0.4.0",
              docs_url="/docs" if _docs else None,
              redoc_url="/redoc" if _docs else None,
              openapi_url="/openapi.json" if _docs else None)


@app.middleware("http")
async def log_requests(request, call_next):
    started = time.time()
    response = await call_next(request)
    # Security headers. Frame protection everywhere except /embed
    # (the embed widget is meant to be framed by other sites).
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if not request.url.path.startswith("/embed"):
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
    logger.info("request method=%s path=%s status=%s ms=%d",
                request.method, request.url.path, response.status_code,
                int((time.time() - started) * 1000))
    return response

_origins = os.getenv(
    "QUADAGENT_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Cron-Secret"],
)


class DocumentItem(BaseModel):
    text: str = Field(max_length=120_000)
    title: str = Field(default="Document", max_length=200)


class ResearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    demo: bool = False
    document_text: str = Field(default="", max_length=120_000)
    document_title: str = Field(default="Uploaded document", max_length=200)
    document_url: str = Field(default="", max_length=2048)
    web_search: bool = True
    deep: bool = False
    template: str = Field(default="standard", max_length=50)
    documents: list[DocumentItem] = Field(default_factory=list, max_length=6)


def _document(req: ResearchRequest):
    """Resolve document inputs to source chunks (URL fetch may fail
    politely — research continues web-only with the error surfaced)."""
    from app.documents import document_sources, fetch_url_text

    text, title, url = req.document_text, req.document_title, req.document_url
    if url and not text:
        try:
            title, text = fetch_url_text(url)
        except Exception as exc:
            from app.documents import UnsafeURLError
            if isinstance(exc, UnsafeURLError):
                raise HTTPException(400, f"Could not fetch that URL: {exc}")
            logger.exception("document URL fetch failed")
            raise HTTPException(400, "Could not fetch that URL.")
    sources = []
    if text.strip():
        sources += document_sources(text, title or "Document", url)
    for i, doc in enumerate(req.documents[:5]):
        if doc.text.strip():
            chunks = document_sources(doc.text, doc.title or f"Document {i + 1}")
            for c in chunks:  # per-doc badge for cross-checking
                c.quality_kind = f"doc:{doc.title or i + 1}"
            sources += chunks
    if (text.strip() or req.documents) and not sources:
        raise HTTPException(400, "Document had no readable text.")
    return sources or None


def _providers(demo: bool):
    if demo or not settings.live_ready:
        return FakeLLM(), FakeSearch(), "demo", None, None
    panel = None
    if settings.panel_enabled and settings.panel_models:
        panel = [
            GroqLLM(settings.groq_api_key, m) for m in settings.panel_models
        ]
    return (
        GroqLLM(settings.groq_api_key, settings.model),
        CachedSearch(__import__("app.multisource", fromlist=["MultiSourceSearch"]).MultiSourceSearch(TavilySearch(settings.tavily_api_key))),
        "live",
        GroqLLM(settings.groq_api_key, settings.fast_model),
        panel,
    )


@app.get("/health")
def health() -> dict:
    from app import store

    return {
        "status": "ok",
        "live_ready": settings.live_ready,
        "persistence": store.enabled(),
    }


@app.get("/metrics")
def metrics_endpoint(request: Request) -> dict:
    """Operational metrics — signed-in users only (was public)."""
    require_user(request)
    return metrics.snapshot()


@app.get("/features")
def features() -> dict:
    from app import store

    return {"shareable_links": store.enabled(), "watch_topics": store.enabled(), "pgvector": os.getenv("QUADAGENT_PGVECTOR")=="1", "embeddings": "hashed-384 hybrid TF-IDF", "accounts": bool(os.getenv("SUPABASE_URL")), "email_alerts": __import__("app.mailer", fromlist=["configured"]).configured(), "redis_cache": bool(os.getenv("UPSTASH_REDIS_REST_URL"))}


@app.post("/research", response_model=ResearchResult)
def research(req: ResearchRequest, request: Request) -> ResearchResult:
    key = research_key(req.question, req.demo, req.document_text,
                       req.document_url, req.web_search, req.deep)
    hit = research_cache.get(key)
    if hit is not None:
        cached = hit.model_copy(deep=True)
        cached.cached = True
        metrics.record_run(cached.mode, 0, cached=True)
        return cached
    enforce_rate_limit(request, req.demo)
    llm, search, mode, fast, panel = _providers(req.demo)
    result = run_research(req.question, llm, search, mode=mode, fast_llm=fast, panel_llms=panel, document=_document(req), web_search=req.web_search, deep=req.deep, template=req.template)
    research_cache.set(key, result)
    metrics.record_run(result.mode, result.stats.seconds, result.verification, stats=result.stats)
    logger.info("research done mode=%s claims=%d dropped=%d seconds=%s",
                result.mode, len(result.claims),
                len(result.dropped_claims), result.stats.seconds)
    return result


@app.post("/research/stream")
def research_stream(req: ResearchRequest, request: Request) -> StreamingResponse:
    enforce_rate_limit(request, req.demo)
    llm, search, mode, fast, panel = _providers(req.demo)

    key = research_key(req.question, req.demo, req.document_text,
                       req.document_url, req.web_search, req.deep)

    def events():
        hit = research_cache.get(key)
        if hit is not None:
            cached = hit.model_copy(deep=True)
            cached.cached = True
            yield f"data: {json.dumps({'type': 'log', 'node': 'cache', 'lines': ['Cache: identical question researched recently — serving verified report']})}\n\n"
            yield f"data: {json.dumps({'type': 'result', 'result': cached.model_dump()})}\n\n"
            return
        try:
            for event in stream_research(
                req.question, llm, search, mode=mode, fast_llm=fast, panel_llms=panel, document=_document(req), web_search=req.web_search, deep=req.deep, template=req.template
            ):
                if event["type"] == "result":
                    research_cache.set(key, event["result"])
                    metrics.record_run(event["result"].mode,
                                       event["result"].stats.seconds,
                                       event["result"].verification,
                                       stats=event["result"].stats)
                    payload = {
                        "type": "result",
                        "result": event["result"].model_dump(),
                    }
                else:
                    payload = event
                yield f"data: {json.dumps(payload)}\n\n"
        except Exception as exc:  # surface failures to the UI, never hang
            msg = str(exc)
            metrics.record_error(quota=("rate_limit" in msg or "429" in msg))
            logger.exception("research stream failed")
            if "rate_limit" in msg or "429" in msg:
                msg = ("Daily free-tier AI quota reached. Live research "
                       "resumes after the quota resets — Demo mode works "
                       "anytime.")
            else:
                msg = "Research failed unexpectedly. Please try again."
            yield f"data: {json.dumps({'type': 'error', 'message': msg})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")



class CompareRequest(BaseModel):
    question_a: str = Field(min_length=1, max_length=2000)
    question_b: str = Field(min_length=1, max_length=2000)
    demo: bool = False
    deep: bool = False


@app.post("/compare")
def compare(req: CompareRequest, request: Request) -> dict:
    """Two topics side by side: full verified pipeline each + a claim
    comparison table. Costs 2 research runs of quota in live mode."""
    enforce_rate_limit(request, req.demo)
    if not req.question_a.strip() or not req.question_b.strip():
        raise HTTPException(400, "Both compare topics are required.")
    llm, search, mode, fast, panel = _providers(req.demo)
    a = run_research(req.question_a, llm, search, mode=mode, fast_llm=fast,
                     panel_llms=panel, deep=req.deep)
    b = run_research(req.question_b, llm, search, mode=mode, fast_llm=fast,
                     panel_llms=panel, deep=req.deep)
    rows = []
    for i in range(max(len(a.claims), len(b.claims))):
        rows.append({
            "a": a.claims[i].text if i < len(a.claims) else "",
            "a_source": a.claims[i].source_id if i < len(a.claims) else "",
            "b": b.claims[i].text if i < len(b.claims) else "",
            "b_source": b.claims[i].source_id if i < len(b.claims) else "",
        })
    return {"a": a.model_dump(), "b": b.model_dump(), "rows": rows}

class FollowupRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    claims: list[Claim] = Field(max_length=50)
    sources: list[Source] = Field(max_length=50)
    demo: bool = False


@app.post("/followup")
def followup(req: FollowupRequest, request: Request) -> dict:
    enforce_rate_limit(request, req.demo)
    llm, _search, _mode, fast, _panel = _providers(req.demo)
    return answer_followup(fast or llm, req.question, req.claims, req.sources)


class TranslateRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=50)
    target: str = Field(default="Hindi", max_length=50)
    demo: bool = False


TRANSLATE_LANGS = {"Hindi", "Urdu", "Marathi", "Bengali", "Tamil",
                   "Telugu", "Kannada", "Malayalam", "Gujarati", "Punjabi",
                   "Spanish", "French", "German", "Arabic", "English"}


@app.post("/translate")
def translate(req: TranslateRequest, request: Request) -> dict:
    """Translate verified claim texts for display. Quotes/citations stay
    in the original language — only the claim rendering changes.
    Auth + caps: this burns LLM quota."""
    user = require_user(request)
    enforce_named_limit(request, "translate", 20, key=user["id"])
    if req.target not in TRANSLATE_LANGS:
        raise HTTPException(400, "Unsupported target language.")
    if not req.texts or len(req.texts) > 50 or any(len(t) > 2000 for t in req.texts):
        raise HTTPException(400, "Translate payload too large (max 50 texts, 2000 chars each).")
    llm, _s, _m, fast, _p = _providers(req.demo)
    judge = fast or llm
    listing = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(req.texts))
    raw = judge.complete(
        f"You are a TRANSLATOR. Translate each numbered line into "
        f"{req.target} (Devanagari script for Hindi). Keep numbers, names "
        f"and percentages exact. Reply with ONLY a JSON array of strings, "
        f"same order, no numbering.",
        listing,
    )
    from app.llm import parse_json_list

    items = parse_json_list(raw)
    if len(items) != len(req.texts):
        return {"translations": req.texts, "translated": False}
    return {"translations": [str(x) for x in items], "translated": True}


UPLOAD_MAX_BYTES = 10 * 1024 * 1024
UPLOAD_TYPES = {".pdf": {"application/pdf", "application/octet-stream"},
                ".txt": {"text/plain", "application/octet-stream"},
                ".md": {"text/markdown", "text/plain", "application/octet-stream"}}


@app.post("/upload")
async def upload(request: Request, file: UploadFile = File(...)) -> dict:
    """Extract text from an uploaded PDF/text file. Auth required,
    streamed with a hard 10 MB cap (aborts mid-stream, never buffers
    an unbounded body), extension + MIME + magic-byte checked.
    Nothing is stored server-side."""
    user = require_user(request)
    enforce_named_limit(request, "upload", 20, key=user["id"])
    name = (file.filename or "document").strip()
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in UPLOAD_TYPES:
        raise HTTPException(415, "Only PDF, TXT or MD files are supported.")
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if ctype and ctype not in UPLOAD_TYPES[ext]:
        raise HTTPException(415, "File type does not match its extension.")
    chunks, total = [], 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > UPLOAD_MAX_BYTES:
            raise HTTPException(413, "File too large (max 10 MB).")
        chunks.append(chunk)
    data = b"".join(chunks)
    try:
        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise HTTPException(415, "That file is not a valid PDF.")
            from app.documents import extract_pdf_text

            text = extract_pdf_text(data)
        else:
            if b"\x00" in data:
                raise HTTPException(415, "That file is not readable text.")
            text = data.decode("utf-8", errors="ignore")
    except HTTPException:
        raise
    except Exception:
        logger.exception("upload extraction failed")
        raise HTTPException(400, "Could not read that file.")
    if not text.strip():
        raise HTTPException(400, "No readable text found in that file.")
    return {"title": name[:200], "text": text[:120_000], "chars": len(text)}


class VerifyRequest(BaseModel):
    statement: str = Field(min_length=1, max_length=2000)
    demo: bool = False


@app.post("/verify")
def verify(req: VerifyRequest, request: Request) -> dict:
    enforce_rate_limit(request, req.demo)
    from app.verify import verify_claim

    llm, search, _mode, fast, panel = _providers(req.demo)
    return verify_claim(fast or llm, search, panel, req.statement)


def _key_owner(request: Request) -> str:
    """Signed-in user owns their keys; without accounts, local owner."""
    from app import store
    token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    user = store.verify_user(token) if token else None
    if user:
        return user.get("email") or user.get("id") or "user"
    if store.enabled():
        raise HTTPException(401, "Sign in to manage API keys.")
    return "local"


class ApiKeyRequest(BaseModel):
    label: str = Field(default="", max_length=60)


@app.post("/api-keys")
def api_key_create(req: ApiKeyRequest, request: Request) -> dict:
    from app.apikeys import generate_key
    try:
        return generate_key(_key_owner(request), req.label.strip()[:60])
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.get("/api-keys")
def api_key_list(request: Request) -> dict:
    from app.apikeys import list_keys
    return {"keys": list_keys(_key_owner(request)),
            "note": "Generated keys are hashed and process-local; they reset on backend restart. Env QUADAGENT_API_KEY_HASHES is the durable option."}


@app.delete("/api-keys/{key_id}")
def api_key_revoke(key_id: str, request: Request) -> dict:
    from app.apikeys import revoke_key
    if not revoke_key(_key_owner(request), key_id):
        raise HTTPException(404, "Key not found.")
    return {"ok": True}


@app.post("/api/v1/research", response_model=ResearchResult)
def public_research(
    req: ResearchRequest, _key: str = Depends(require_api_key)
) -> ResearchResult:
    """Public API: same verified pipeline, API-key auth + rate limit."""
    llm, search, mode, fast, panel = _providers(req.demo)
    return run_research(
        req.question, llm, search, mode=mode, fast_llm=fast,
        panel_llms=panel, document=_document(req), web_search=req.web_search, deep=req.deep, template=req.template,
    )


@app.post("/api/v1/verify")
def public_verify(
    req: VerifyRequest, _key: str = Depends(require_api_key)
) -> dict:
    from app.verify import verify_claim

    llm, search, _mode, fast, panel = _providers(req.demo)
    return verify_claim(fast or llm, search, panel, req.statement)


class ShareRequest(BaseModel):
    result: ResearchResult
    is_public: bool = False  # private by default; public is opt-in
    gallery: bool = False


@app.post("/share")
def share(req: ShareRequest, request: Request) -> dict:
    from app import store

    if not store.enabled():
        raise HTTPException(503, "Shareable links need Supabase setup (docs/SUPABASE_SETUP.md).")
    user = require_user(request)
    enforce_named_limit(request, "share", 30, key=user["id"])
    if len(req.result.model_dump_json()) > 500_000:
        raise HTTPException(413, "Report too large to share.")
    try:
        payload = req.result.model_dump()
        payload["_gallery"] = bool(req.gallery and req.is_public)
        report_id = store.save_report(req.result.question, payload,
                                      user_id=user.get("id"), is_public=req.is_public)
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    return {"id": report_id, "path": f"/r/{report_id}"}


@app.get("/shared/{report_id}")
def shared(report_id: str, request: Request) -> dict:
    """Public only when is_public is explicitly true. Private (or
    legacy NULL) reports: owner-only with auth. 404 otherwise."""
    from app import store

    try:
        row = store.load_report(report_id)
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    if not row:
        raise HTTPException(404, "Report not found (or private).")
    if row.get("is_public") is True:
        return {k: v for k, v in row.items() if k != "user_id"}
    user = optional_user(request)
    if user and row.get("user_id") and row["user_id"] == user.get("id"):
        return row
    raise HTTPException(404, "Report not found (or private).")


@app.get("/gallery")
def gallery() -> dict:
    """Public gallery of opt-in shared verified reports."""
    from app import store
    try:
        return {"items": store.list_gallery()}
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")


@app.get("/my-reports")
def my_reports(request: Request) -> dict:
    from app import store
    token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    user = store.verify_user(token)
    if not user:
        raise HTTPException(401, "Sign in required.")
    return {"user": {"id": user.get("id"), "email": user.get("email")},
            "reports": store.list_user_reports(user["id"])}


class WatchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    interval_hours: int = Field(default=24, ge=1, le=24 * 7)


class WatchTimerRequest(BaseModel):
    interval_hours: int = Field(ge=1, le=24 * 7)


# Per-topic timer choices (Maalik 2026-12-16). 6h = 4 live runs/day/topic.
WATCH_INTERVALS = {6: "Every 6 hours", 24: "Daily",
                   48: "Every 2 days", 168: "Weekly"}


def _watch_interval(meta: dict) -> int:
    try:
        hours = int(meta.get("interval_hours") or 24)
    except (TypeError, ValueError):
        hours = 24
    return hours if hours in WATCH_INTERVALS else 24


def _parse_iso(value):
    from datetime import datetime, timezone
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _watch_due(topic: dict, now=None) -> bool:
    """Due = never checked, or next_check_at reached. Legacy topics with
    no timer fall back to last_checked + interval."""
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone.utc)
    if not topic.get("last_checked"):
        return True
    meta = (topic.get("last_result") or {}).get("_watch") or {}
    next_at = _parse_iso(meta.get("next_check_at"))
    if next_at is None:
        last = _parse_iso(topic.get("last_checked"))
        if last is None:
            return True
        next_at = last + timedelta(hours=_watch_interval(meta))
    return next_at <= now


def _next_check_iso(interval_hours: int, base=None) -> str:
    from datetime import datetime, timedelta, timezone
    base = base or datetime.now(timezone.utc)
    return (base + timedelta(hours=interval_hours)).isoformat()


def _watch_summary(topic: dict) -> dict:
    """UI-ready watch topic: diff/alert state, no heavy result payload."""
    last = topic.get("last_result") or {}
    meta = last.get("_watch") or {}
    claims = [c.get("text", "") for c in last.get("claims", [])]
    interval = _watch_interval(meta)
    next_at = meta.get("next_check_at")
    if not next_at and topic.get("last_checked"):
        last_dt = _parse_iso(topic.get("last_checked"))
        if last_dt:
            next_at = _next_check_iso(interval, last_dt)
    return {
        "id": topic["id"],
        "question": topic["question"],
        "created_at": topic.get("created_at"),
        "last_checked": topic.get("last_checked"),
        "alert": bool(meta.get("alert")),
        "seen": bool(meta.get("seen", True)),
        "diff": meta.get("diff") or {"added": [], "removed": [],
                                      "changed_count": 0, "baseline": False},
        "claims": claims,
        "claim_count": len(claims),
        "interval_hours": interval,
        "frequency": WATCH_INTERVALS[interval],
        "next_check_at": next_at,
        "due": _watch_due(topic),
    }


def _check_topic(topic: dict, demo: bool) -> dict:
    """Re-run one watched question, diff verified claims vs the previous
    snapshot, persist diff + alert flag. First check sets the baseline
    (no alert — everything is 'new' by definition)."""
    from app import store

    llm, search, mode, fast, panel = _providers(demo)
    result = run_research(
        topic["question"], llm, search, mode=mode, fast_llm=fast,
        panel_llms=panel,
    )
    previous = topic.get("last_result") or {}
    baseline = not previous.get("claims")
    old_claims = {c["text"] for c in previous.get("claims", [])}
    new_claims = {c.text for c in result.claims}
    added = sorted(new_claims - old_claims)
    removed = sorted(old_claims - new_claims)
    changed = bool(added or removed) and not baseline
    diff = {"added": added, "removed": removed,
            "changed_count": len(added) + len(removed),
            "baseline": baseline}
    prev_meta = previous.get("_watch") or {}
    interval = _watch_interval(prev_meta)
    meta = {"diff": diff, "alert": changed, "seen": not changed,
            "mode": mode, "interval_hours": interval,
            "next_check_at": _next_check_iso(interval)}
    store.update_watch_topic(topic["id"], result.model_dump(), meta=meta)
    emailed = False
    if changed:
        from app.mailer import send_alert
        emailed = send_alert(topic["question"], added, removed)
    metrics.record_run(result.mode, result.stats.seconds,
                       result.verification, stats=result.stats)
    return {
        "id": topic["id"],
        "question": topic["question"],
        "changed": changed,
        "baseline": baseline,
        "alert": changed,
        "added": added,
        "removed": removed,
        "diff": diff,
        "interval_hours": interval,
        "next_check_at": meta["next_check_at"],
        "emailed": emailed,
        "result": result.model_dump(),
    }


def _owned_topic(topic_id: str, user: dict) -> dict:
    """Fetch a topic only if `user` owns it. 404 (not 403) for other
    users' topics so existence/ids are not leaked."""
    from app import store
    topic = store.get_watch_topic(topic_id)
    if not topic or topic.get("user_id") != user.get("id"):
        raise HTTPException(404, "Watch topic not found.")
    return topic


@app.post("/watch")
def watch_add(req: WatchRequest, request: Request) -> dict:
    from app import store
    user = require_user(request)
    enforce_named_limit(request, "watch_add", 30, key=user["id"])

    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Watch question must not be empty.")
    if req.interval_hours not in WATCH_INTERVALS:
        raise HTTPException(
            400, f"interval_hours must be one of {sorted(WATCH_INTERVALS)}.")
    try:
        topic_id = store.add_watch_topic(question, req.interval_hours, user_id=user["id"])
        topic = store.get_watch_topic(topic_id)
        return {"id": topic_id,
                "topic": _watch_summary(topic) if topic else None,
                "persistent": store.enabled()}
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")


@app.get("/watch")
def watch_list(request: Request) -> dict:
    from app import store
    user = require_user(request)
    try:
        topics = [_watch_summary(t) for t in store.list_watch_topics(user["id"])]
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    return {"topics": topics,
            "alerts": sum(1 for t in topics if t["alert"]),
            "persistent": store.enabled()}


@app.post("/watch/check-all")
def watch_check_all(request: Request, demo: bool = False) -> dict:
    """Scheduler entry point: re-check DUE watch topics only (per-topic
    timer; never-checked counts as due), capped, diff
    claims, raise alerts on change. Requires a valid
    QUADAGENT_CRON_SECRET (header X-Cron-Secret) or a signed-in user;
    no unauthenticated sweeps. See docs/AUTOMATION.md."""
    from app import store

    # Cron secret or signed-in user only — no unauthenticated sweeps.
    user = require_cron_or_user(request)
    enforce_named_limit(request, "watch_check_all", 12,
                        key=(user or {}).get("id", "cron"))
    try:
        topics = store.list_watch_topics()
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    cap = int(os.getenv("QUADAGENT_WATCH_MAX", "10"))
    due = [t for t in topics if _watch_due(t)]
    results = []
    for topic in due[:cap]:
        try:
            checked = _check_topic(topic, demo)
            results.append({k: checked[k] for k in
                            ("id", "question", "changed", "baseline",
                             "alert", "added", "removed", "diff")})
        except Exception as exc:  # one bad topic must not kill the sweep
            logger.exception("watch check failed topic=%s", topic.get("id"))
            results.append({"id": topic.get("id"),
                            "question": topic.get("question"),
                            "changed": False, "alert": False,
                            "error": "check failed"})
    return {"checked": len(results),
            "skipped": max(0, len(due) - cap),
            "skipped_not_due": len(topics) - len(due),
            "alerts": sum(1 for r in results if r.get("alert")),
            "results": results}


@app.post("/watch/{topic_id}/check")
def watch_check(topic_id: str, request: Request, demo: bool = False) -> dict:
    """Re-run a watched question and diff verified claims vs last check."""
    from app import store
    user = require_user(request)
    enforce_named_limit(request, "watch_check", 30, key=user["id"])
    topic = _owned_topic(topic_id, user)
    try:
        return _check_topic(topic, demo)
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")


@app.patch("/watch/{topic_id}/timer")
def watch_timer(topic_id: str, req: WatchTimerRequest, request: Request) -> dict:
    """Edit a topic's timer. Next check = last_checked + new interval
    (never checked stays due immediately)."""
    from app import store
    user = require_user(request)
    if req.interval_hours not in WATCH_INTERVALS:
        raise HTTPException(
            400, f"interval_hours must be one of {sorted(WATCH_INTERVALS)}.")
    topic = _owned_topic(topic_id, user)
    last_dt = _parse_iso(topic.get("last_checked"))
    next_at = (_next_check_iso(req.interval_hours, last_dt)
               if last_dt else None)
    try:
        store.update_watch_meta(topic_id, {
            "interval_hours": req.interval_hours,
            "next_check_at": next_at})
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    topic = store.get_watch_topic(topic_id)
    return {"ok": True, "topic": _watch_summary(topic) if topic else None}


@app.get("/watch/{topic_id}/report")
def watch_report(topic_id: str, request: Request) -> dict:
    """Full latest verified report for a watch topic (the answer)."""
    user = require_user(request)
    topic = _owned_topic(topic_id, user)
    last = dict(topic.get("last_result") or {})
    if not last.get("claims") and not last.get("question"):
        raise HTTPException(
            404, "No answer yet — run Check now to create the first report.")
    last.pop("_watch", None)
    return {"topic": _watch_summary(topic), "report": last}


@app.post("/watch/{topic_id}/seen")
def watch_seen(topic_id: str, request: Request) -> dict:
    from app import store
    user = require_user(request)
    _owned_topic(topic_id, user)
    try:
        if not store.mark_watch_seen(topic_id):
            raise HTTPException(404, "Watch topic not found.")
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    topic = store.get_watch_topic(topic_id)
    return {"ok": True, "topic": _watch_summary(topic) if topic else None}


@app.delete("/watch/{topic_id}")
def watch_delete(topic_id: str, request: Request) -> dict:
    from app import store
    user = require_user(request)
    _owned_topic(topic_id, user)
    try:
        if not store.delete_watch_topic(topic_id):
            raise HTTPException(404, "Watch topic not found.")
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    return {"ok": True}



def _digest_data(user_id: str | None) -> dict:
    """Scheduled research digest: latest verified answer per watch topic,
    newest first. The daily/weekly sweep keeps these fresh; this is the
    read view (also emailable via POST /digest/send)."""
    from app import store
    try:
        topics = store.list_watch_topics(user_id)
    except store.StoreError as exc:
        logger.exception("persistence error"); raise HTTPException(502, "Persistence is temporarily unavailable.")
    items = []
    for t in topics:
        last = t.get("last_result") or {}
        summary = _watch_summary(t)
        items.append({**summary,
                      "summary": last.get("summary", ""),
                      "trust_claims": summary["claims"][:3]})
    items.sort(key=lambda x: x.get("last_checked") or "", reverse=True)
    return {"items": items, "alerts": sum(1 for i in items if i["alert"]),
            "generated_for": "watch topics"}


@app.get("/digest")
def digest(request: Request) -> dict:
    """Your digest: latest verified answer per YOUR watch topic."""
    user = require_user(request)
    return _digest_data(user["id"])


@app.post("/digest/send")
def digest_send(request: Request) -> dict:
    """Email the digest. Cron secret (all topics) or signed-in user
    (own topics). Graceful no-op until mailer configured."""
    user = require_cron_or_user(request)
    enforce_named_limit(request, "digest_send", 6,
                        key=(user or {}).get("id", "cron"))
    from app.mailer import configured, send_alert
    if not configured():
        return {"sent": False, "reason": "email not configured"}
    data = _digest_data(user["id"] if user else None)
    lines = [f"• {i['question']}: {i['summary'] or 'no answer yet'}"
             for i in data["items"]]
    sent = send_alert("Your QuadAgent research digest",
                      lines or ["No watch topics yet."], [])
    return {"sent": sent, "topics": len(data["items"])}

@app.post("/jobs")
def create_job(req: ResearchRequest, request: Request) -> dict:
    """Queue a research run; poll GET /jobs/{id}. SSE path unchanged."""
    from app import jobs
    user = require_user(request)
    enforce_rate_limit(request, req.demo)
    llm, search, mode, fast, panel = _providers(req.demo)
    document = _document(req)
    def run(progress, cancelled):
        result = None
        for event in stream_research(req.question, llm, search, mode=mode,
                                     fast_llm=fast, panel_llms=panel,
                                     document=document, web_search=req.web_search, deep=req.deep, template=req.template):
            if cancelled():
                raise RuntimeError("cancelled by user")
            if event["type"] == "log":
                for line in event["lines"]: progress(line)
            elif event["type"] == "result":
                result = event["result"]
        metrics.record_run(result.mode, result.stats.seconds, result.verification, stats=result.stats)
        return result.model_dump()
    return {"job_id": jobs.submit(run, req.question, owner=user["id"]), "status": "queued"}


@app.get("/jobs/{job_id}")
def job_status(job_id: str, request: Request) -> dict:
    from app import jobs
    user = require_user(request)
    job = jobs.status(job_id)
    if not job or job.get("owner") != user["id"]:
        raise HTTPException(404, "Job not found (jobs are process-local).")
    return {k: v for k, v in job.items() if k != "owner"}


@app.delete("/jobs/{job_id}")
def job_cancel(job_id: str, request: Request) -> dict:
    from app import jobs
    user = require_user(request)
    job = jobs.status(job_id)
    if not job or job.get("owner") != user["id"]:
        raise HTTPException(404, "Job not found (jobs are process-local).")
    return {"cancelled": jobs.cancel(job_id)}
