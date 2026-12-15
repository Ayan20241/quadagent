"""Core data contracts shared by every agent."""
from pydantic import BaseModel, Field

# Critic verdicts (Phase 2)
SUPPORTED = "SUPPORTED"
UNSUPPORTED = "UNSUPPORTED"
CONTRADICTED = "CONTRADICTED"
NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"


class Source(BaseModel):
    id: str  # e.g. "S1" — the only thing the writer may cite
    title: str
    url: str
    content: str
    sub_question: str = ""
    quality_score: int = 0
    quality_label: str = ""
    quality_kind: str = ""
    relevance_score: float = 0.0  # hybrid TF-IDF+embedding, 0-100
    semantic_score: float = 0.0  # dense embedding cosine, 0-100
    source_type: str = "web"  # web|wikipedia|arxiv|document


class Claim(BaseModel):
    text: str
    source_id: str
    quote: str  # exact supporting passage copied from the source
    citation_valid: bool = False
    drop_reason: str = ""
    # Critic (Phase 2)
    verdict: str = ""  # SUPPORTED | UNSUPPORTED | CONTRADICTED | NEEDS_MORE_EVIDENCE
    verdict_reason: str = ""
    panel_votes: list[dict] = Field(default_factory=list)  # [{model, verdict, reason}]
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
    models_used: list[str] = Field(default_factory=list)
    agent_seconds: dict = Field(default_factory=dict)  # planner/retriever/...
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0  # free tier = 0; estimate hook for paid tiers


class ResearchResult(BaseModel):
    question: str
    sub_questions: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)  # kept claims only
    dropped_claims: list[Claim] = Field(default_factory=list)
    verification: VerificationStats = Field(default_factory=VerificationStats)
    stats: RunStats = Field(default_factory=RunStats)
    summary: str = ""
    log: list[str] = Field(default_factory=list)
    mode: str = "live"  # "live" | "demo"
    cached: bool = False  # served from research cache
