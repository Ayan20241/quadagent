"""QuadAgent API: health, research, and streaming research (SSE) for the
live Agent Room. Without API keys everything runs in demo mode."""
import json
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.config import settings
from app.followup import answer_followup
from app.graph import run_research, stream_research
from app.llm import FakeLLM, GroqLLM
from app.models import Claim, ResearchResult, Source
from app.search import FakeSearch, TavilySearch

app = FastAPI(title="QuadAgent", version="0.3.0")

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
        TavilySearch(settings.tavily_api_key),
        "live",
        GroqLLM(settings.groq_api_key, settings.fast_model),
        panel,
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "live_ready": settings.live_ready}


@app.post("/research", response_model=ResearchResult)
def research(req: ResearchRequest) -> ResearchResult:
    llm, search, mode, fast, panel = _providers(req.demo)
    return run_research(req.question, llm, search, mode=mode, fast_llm=fast, panel_llms=panel)


@app.post("/research/stream")
def research_stream(req: ResearchRequest) -> StreamingResponse:
    llm, search, mode, fast, panel = _providers(req.demo)

    def events():
        try:
            for event in stream_research(
                req.question, llm, search, mode=mode, fast_llm=fast, panel_llms=panel
            ):
                if event["type"] == "result":
                    payload = {
                        "type": "result",
                        "result": event["result"].model_dump(),
                    }
                else:
                    payload = event
                yield f"data: {json.dumps(payload)}\n\n"
        except Exception as exc:  # surface failures to the UI, never hang
            msg = str(exc)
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
def followup(req: FollowupRequest) -> dict:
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
