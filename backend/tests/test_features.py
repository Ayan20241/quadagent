"""Tests for post-MVP features — all offline."""
import hashlib
import json
import os

from fastapi.testclient import TestClient

from app.agents.critic import _aggregate, review
from app.documents import chunk_text, document_sources
from app.followup import answer_followup
from app.llm import FakeLLM
from app.main import app
from app.models import Claim, Source
from app.scoring import score_source
from app.search import FakeSearch


def test_source_scoring_tiers():
    assert score_source("https://rbi.org.in/x")[0] >= 80
    assert score_source("https://example.edu/paper")[2] == "academic"
    assert score_source("https://medium.com/@a/post")[0] < 50
    assert score_source("https://randomco.com/page")[1] in ("Moderate", "Good")


def test_panel_aggregation():
    assert _aggregate(["SUPPORTED", "SUPPORTED", "UNSUPPORTED"]) == "SUPPORTED"
    assert _aggregate(["SUPPORTED", "UNSUPPORTED"]) == "NEEDS_MORE_EVIDENCE"
    assert _aggregate([]) == "NEEDS_MORE_EVIDENCE"
    assert _aggregate(["UNSUPPORTED", "UNSUPPORTED", "SUPPORTED"]) == "UNSUPPORTED"


class SplitJudge(FakeLLM):
    model_name = "split-judge"

    def complete(self, system, user):
        if "numbered claims" in system:
            return json.dumps([{"verdict": "UNSUPPORTED", "reason": "no"}])
        return super().complete(system, user)


def test_panel_split_needs_more_evidence():
    claim = Claim(text="UPI processed 16.7 billion transactions.",
                  source_id="S1", quote="UPI processed 16.7 billion")
    reviewed = review([FakeLLM(), SplitJudge()], FakeSearch(), [claim], [])
    assert reviewed[0].verdict == "NEEDS_MORE_EVIDENCE"
    assert len(reviewed[0].panel_votes) == 2


def test_followup_grounded_and_uncovered():
    claims = [Claim(text="UPI processed 16.7 billion transactions in October 2026.",
                    source_id="S1", quote="q")]
    sources = [Source(id="S1", title="t", url="u", content="c")]
    ans = answer_followup(FakeLLM(), "How many transactions?", claims, sources)
    assert ans["covered"] and ans["cited_claims"]
    ans2 = answer_followup(FakeLLM(), "Who founded it?", claims, sources)
    assert not ans2["covered"]


def test_document_chunking():
    text = "Sentence one is here. " * 200
    chunks = chunk_text(text)
    assert 1 <= len(chunks) <= 8
    sources = document_sources(text, "My Doc")
    assert sources and sources[0].quality_kind == "document"


def test_api_key_gate(monkeypatch):
    client = TestClient(app)
    # Disabled by default -> 503
    monkeypatch.delenv("QUADAGENT_API_KEY_HASHES", raising=False)
    assert client.post("/api/v1/verify",
                       json={"statement": "x", "demo": True}).status_code == 503
    key = "qa_testkey123"
    monkeypatch.setenv(
        "QUADAGENT_API_KEY_HASHES",
        hashlib.sha256(key.encode()).hexdigest(),
    )
    assert client.post("/api/v1/verify",
                       json={"statement": "x", "demo": True}).status_code == 401
    ok = client.post("/api/v1/verify",
                     json={"statement": "UPI accounts for 90% of payments.",
                           "demo": True},
                     headers={"X-API-Key": key})
    assert ok.status_code == 200
    assert ok.json()["verdict"] == "UNSUPPORTED"


def test_share_disabled_without_supabase(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    client = TestClient(app)
    assert client.get("/features").json()["shareable_links"] is False
    assert client.get("/health").json()["persistence"] is False
