"""QuadAgent API. Phase 1: health + one research endpoint.

Without API keys the API runs in demo mode (fake LLM/search) so the full
pipeline is exercisable at zero cost; set GROQ_API_KEY and TAVILY_API_KEY
in backend/.env for live runs."""
from fastapi import FastAPI
from pydantic import BaseModel

from app.config import settings
from app.graph import run_research
from app.llm import FakeLLM, GroqLLM
from app.models import ResearchResult
from app.search import FakeSearch, TavilySearch

app = FastAPI(title="QuadAgent", version="0.1.0")


class ResearchRequest(BaseModel):
    question: str
    demo: bool = False


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "live_ready": settings.live_ready}


@app.post("/research", response_model=ResearchResult)
def research(req: ResearchRequest) -> ResearchResult:
    if req.demo or not settings.live_ready:
        return run_research(req.question, FakeLLM(), FakeSearch(), mode="demo")
    llm = GroqLLM(settings.groq_api_key, settings.model)
    fast = GroqLLM(settings.groq_api_key, settings.fast_model)
    search = TavilySearch(settings.tavily_api_key)
    return run_research(req.question, llm, search, mode="live", fast_llm=fast)
