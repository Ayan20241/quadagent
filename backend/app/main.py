"""QuadAgent API: health, research, and streaming research (SSE) for the
live Agent Room. Without API keys everything runs in demo mode."""
import json
import logging
import os
import time

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.cache import CachedSearch, research_cache, research_key
from app.config import settings
from app.apikeys import require_api_key
from app.followup import answer_followup
from app.graph import run_research, stream_research
from app.llm import FakeLLM, GroqLLM
from app import metrics
from app.ratelimit import enforce_rate_limit
from app.models import Claim, ResearchResult, Source
from app.search import FakeSearch, TavilySearch

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("quadagent")

app = FastAPI(title="QuadAgent", version="0.4.0")


@app.middleware("http")
async def log_requests(request, call_next):
    started = time.time()
    response = await call_next(request)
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
    allow_methods=["*"],
    allow_headers=["*"],
)


class ResearchRequest(BaseModel):
    question: str
    demo: bool = False
    document_text: str = ""
    document_title: str = "Uploaded document"
    document_url: str = ""
    web_search: bool = True


def _document(req: ResearchRequest):
    """Resolve document inputs to source chunks (URL fetch may fail
    politely — research continues web-only with the error surfaced)."""
    from app.documents import document_sources, fetch_url_text

    text, title, url = req.document_text, req.document_title, req.document_url
    if url and not text:
        try:
            title, text = fetch_url_text(url)
        except Exception as exc:
            raise HTTPException(400, f"Could not fetch that URL: {exc}")
    if not text.strip():
        return None
    sources = document_sources(text, title or "Document", url)
    if not sources:
        raise HTTPException(400, "Document had no readable text.")
    return sources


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
def metrics_endpoint() -> dict:
    """Live operational metrics since process start (see app/metrics.py)."""
    return metrics.snapshot()


@app.get("/features")
def features() -> dict:
    from app import store

    return {"shareable_links": store.enabled(), "watch_topics": store.enabled(), "pgvector": os.getenv("QUADAGENT_PGVECTOR")=="1", "embeddings": "hashed-384 hybrid TF-IDF", "accounts": bool(os.getenv("SUPABASE_URL")), "redis_cache": bool(os.getenv("UPSTASH_REDIS_REST_URL"))}


@app.post("/research", response_model=ResearchResult)
def research(req: ResearchRequest, request: Request) -> ResearchResult:
    key = research_key(req.question, req.demo, req.document_text,
                       req.document_url, req.web_search)
    hit = research_cache.get(key)
    if hit is not None:
        cached = hit.model_copy(deep=True)
        cached.cached = True
        metrics.record_run(cached.mode, 0, cached=True)
        return cached
    enforce_rate_limit(request, req.demo)
    llm, search, mode, fast, panel = _providers(req.demo)
    result = run_research(req.question, llm, search, mode=mode, fast_llm=fast, panel_llms=panel, document=_document(req), web_search=req.web_search)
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
                       req.document_url, req.web_search)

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
                req.question, llm, search, mode=mode, fast_llm=fast, panel_llms=panel, document=_document(req), web_search=req.web_search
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
            yield f"data: {json.dumps({'type': 'error', 'message': msg})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


class FollowupRequest(BaseModel):
    question: str
    claims: list[Claim]
    sources: list[Source]
    demo: bool = False


@app.post("/followup")
def followup(req: FollowupRequest, request: Request) -> dict:
    enforce_rate_limit(request, req.demo)
    llm, _search, _mode, fast, _panel = _providers(req.demo)
    return answer_followup(fast or llm, req.question, req.claims, req.sources)


class TranslateRequest(BaseModel):
    texts: list[str]
    target: str = "Hindi"
    demo: bool = False


@app.post("/translate")
def translate(req: TranslateRequest) -> dict:
    """Translate verified claim texts for display. Quotes/citations stay
    in the original language — only the claim rendering changes."""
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


@app.post("/upload")
async def upload(file: UploadFile = File(...)) -> dict:
    """Extract text from an uploaded PDF/text file (max 10 MB). The text
    is returned to the browser and sent back with the research request —
    nothing is stored server-side."""
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "File too large (max 10 MB).")
    name = file.filename or "document"
    try:
        if name.lower().endswith(".pdf"):
            from app.documents import extract_pdf_text

            text = extract_pdf_text(data)
        else:
            text = data.decode("utf-8", errors="ignore")
    except Exception as exc:
        raise HTTPException(400, f"Could not read that file: {exc}")
    if not text.strip():
        raise HTTPException(400, "No readable text found in that file.")
    return {"title": name, "text": text[:120_000], "chars": len(text)}


class VerifyRequest(BaseModel):
    statement: str
    demo: bool = False


@app.post("/verify")
def verify(req: VerifyRequest, request: Request) -> dict:
    enforce_rate_limit(request, req.demo)
    from app.verify import verify_claim

    llm, search, _mode, fast, panel = _providers(req.demo)
    return verify_claim(fast or llm, search, panel, req.statement)


@app.post("/api/v1/research", response_model=ResearchResult)
def public_research(
    req: ResearchRequest, _key: str = Depends(require_api_key)
) -> ResearchResult:
    """Public API: same verified pipeline, API-key auth + rate limit."""
    llm, search, mode, fast, panel = _providers(req.demo)
    return run_research(
        req.question, llm, search, mode=mode, fast_llm=fast,
        panel_llms=panel, document=_document(req), web_search=req.web_search,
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
    is_public: bool = True


@app.post("/share")
def share(req: ShareRequest, request: Request) -> dict:
    from app import store

    if not store.enabled():
        raise HTTPException(503, "Shareable links need Supabase setup (docs/SUPABASE_SETUP.md).")
    try:
        token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        user = store.verify_user(token) if token else None
        report_id = store.save_report(req.result.question, req.result.model_dump(),
                                      user_id=(user or {}).get("id"), is_public=req.is_public)
    except store.StoreError as exc:
        raise HTTPException(502, f"Persistence error: {exc}")
    return {"id": report_id, "path": f"/r/{report_id}"}


@app.get("/shared/{report_id}")
def shared(report_id: str) -> dict:
    from app import store

    try:
        row = store.load_report(report_id)
    except store.StoreError as exc:
        raise HTTPException(502, f"Persistence error: {exc}")
    if not row or row.get("is_public") is False:
        raise HTTPException(404, "Report not found (or private).")
    return row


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
    question: str


@app.post("/watch")
def watch_add(req: WatchRequest) -> dict:
    from app import store

    if not store.enabled():
        raise HTTPException(503, "Watch topics need Supabase setup (docs/SUPABASE_SETUP.md).")
    try:
        return {"id": store.add_watch_topic(req.question)}
    except store.StoreError as exc:
        raise HTTPException(502, f"Persistence error: {exc}")


@app.get("/watch")
def watch_list() -> dict:
    from app import store

    try:
        return {"topics": store.list_watch_topics()}
    except store.StoreError as exc:
        raise HTTPException(502, f"Persistence error: {exc}")


@app.post("/watch/{topic_id}/check")
def watch_check(topic_id: str, demo: bool = False) -> dict:
    """Re-run a watched question and diff verified claims vs last check.
    Call from any scheduler (cron-job.org free, GitHub Actions, etc.)."""
    from app import store

    topics = {t["id"]: t for t in store.list_watch_topics()}
    topic = topics.get(topic_id)
    if not topic:
        raise HTTPException(404, "Watch topic not found.")
    llm, search, mode, fast, panel = _providers(demo)
    result = run_research(
        topic["question"], llm, search, mode=mode, fast_llm=fast, panel_llms=panel
    )
    old_claims = {
        c["text"] for c in (topic.get("last_result") or {}).get("claims", [])
    }
    new_claims = {c.text for c in result.claims}
    store.update_watch_topic(topic_id, result.model_dump())
    return {
        "question": topic["question"],
        "changed": old_claims != new_claims,
        "added": sorted(new_claims - old_claims),
        "removed": sorted(old_claims - new_claims),
        "result": result.model_dump(),
    }


@app.post("/jobs")
def create_job(req: ResearchRequest, request: Request) -> dict:
    """Queue a research run; poll GET /jobs/{id}. SSE path unchanged."""
    from app import jobs
    enforce_rate_limit(request, req.demo)
    llm, search, mode, fast, panel = _providers(req.demo)
    document = _document(req)
    def run(progress, cancelled):
        result = None
        for event in stream_research(req.question, llm, search, mode=mode,
                                     fast_llm=fast, panel_llms=panel,
                                     document=document, web_search=req.web_search):
            if cancelled():
                raise RuntimeError("cancelled by user")
            if event["type"] == "log":
                for line in event["lines"]: progress(line)
            elif event["type"] == "result":
                result = event["result"]
        metrics.record_run(result.mode, result.stats.seconds, result.verification, stats=result.stats)
        return result.model_dump()
    return {"job_id": jobs.submit(run, req.question), "status": "queued"}


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    from app import jobs
    job = jobs.status(job_id)
    if not job:
        raise HTTPException(404, "Job not found (jobs are process-local).")
    return job


@app.delete("/jobs/{job_id}")
def job_cancel(job_id: str) -> dict:
    from app import jobs
    return {"cancelled": jobs.cancel(job_id)}
