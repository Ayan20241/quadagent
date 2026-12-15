"""Core data contracts shared by every agent."""
from pydantic import BaseModel, Field


class Source(BaseModel):
    id: str  # e.g. "S1" — the only thing the writer may cite
    title: str
    url: str
    content: str
    sub_question: str = ""


class Claim(BaseModel):
    text: str
    source_id: str
    quote: str  # exact supporting passage copied from the source
    # Filled by validation in Phase 1; the critic agent owns verdicts in Phase 2.
    citation_valid: bool = False
    drop_reason: str = ""


class ResearchResult(BaseModel):
    question: str
    sub_questions: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)  # kept claims only
    dropped_claims: list[Claim] = Field(default_factory=list)
    log: list[str] = Field(default_factory=list)
    mode: str = "live"  # "live" | "demo"
