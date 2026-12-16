"""Core data contracts shared by every agent."""
from pydantic import BaseModel, Field

# Critic verdicts (Phase 2)
SUPPORTED = "SUPPORTED"
UNSUPPORTED = "UNSUPPORTED"
CONTRADICTED = "CONTRADICTED"
NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"


class Source(BaseModel):
    id: str = Field(max_length=50)  # e.g. "S1" — the only thing the writer may cite
    title: str = Field(max_length=500)
    url: str = Field(max_length=2048)
    content: str = Field(max_length=20000)
    sub_question: str = Field(default="", max_length=500)
    quality_score: int = 0
    quality_label: str = Field(default="", max_length=50)
    quality_kind: str = Field(default="", max_length=100)
    relevance_score: float = 0.0  # hybrid TF-IDF+embedding, 0-100
    semantic_score: float = 0.0  # dense embedding cosine, 0-100
    source_type: str = Field(default="web", max_length=50)  # web|wikipedia|arxiv|document


class Claim(BaseModel):
    text: str = Field(max_length=4000)
    source_id: str = Field(max_length=50)
    quote: str = Field(max_length=4000)  # exact supporting passage copied from the source
    citation_valid: bool = False
    drop_reason: str = Field(default="", max_length=1000)
    # Critic (Phase 2)
    verdict: str = Field(default="", max_length=50)  # SUPPORTED | UNSUPPORTED | CONTRADICTED | NEEDS_MORE_EVIDENCE
    verdict_reason: str = Field(default="", max_length=2000)
    panel_votes: list[dict] = Field(default_factory=list, max_length=10)  # [{model, verdict, reason}]
    confidence: int = 0  # 0-100, panel agreement + source quality + quote
    round: int = 0  # revision round in which this version was written


class VerificationStats(BaseModel):
    claims_checked: int = 0
    supported: int = 0
    unsupported: int = 0
    contradicted: int = 0
    needs_more_evidence: int = 0
    dropped: int = 0
    revision_rounds: int = 0


class RunStats(BaseModel):
    seconds: float = 0.0
    llm_calls: int = 0
    searches: int = 0
    models_used: list[str] = Field(default_factory=list, max_length=20)
    agent_seconds: dict = Field(default_factory=dict)  # planner/retriever/...
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0  # free tier = 0; estimate hook for paid tiers


class ResearchResult(BaseModel):
    question: str = Field(max_length=2000)
    sub_questions: list[str] = Field(default_factory=list, max_length=20)
    sources: list[Source] = Field(default_factory=list, max_length=100)
    claims: list[Claim] = Field(default_factory=list, max_length=100)
    dropped_claims: list[Claim] = Field(default_factory=list, max_length=100)
    verification: VerificationStats = Field(default_factory=VerificationStats)
    stats: RunStats = Field(default_factory=RunStats)
    summary: str = Field(default="", max_length=10000)
    log: list[str] = Field(default_factory=list, max_length=200)
    mode: str = Field(default="live", max_length=20)  # "live" | "demo"
    cached: bool = False  # served from research cache
