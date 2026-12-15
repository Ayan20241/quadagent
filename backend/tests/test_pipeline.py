"""Pipeline tests — all offline, fake LLM/search."""
import json

from fastapi.testclient import TestClient

from app.agents.critic import judge_entailment
from app.agents.writer import validate_citations
from app.graph import run_research
from app.llm import FakeLLM, parse_json_list
from app.main import app
from app.models import Claim, Source
from app.search import FakeSearch


def test_demo_pipeline_end_to_end():
    """Phase 1+2 demo script: fabricated quote dropped by citation check,
    overstated 90% claim rejected by critic, revised, then supported."""
    result = run_research(
        "What is the current market share of UPI in India?",
        FakeLLM(),
        FakeSearch(),
        mode="demo",
    )
    assert len(result.sub_questions) == 3
    assert len(result.sources) == 2
    # 2 clean claims + 1 revised claim, all SUPPORTED.
    assert len(result.claims) == 3
    assert all(c.verdict == "SUPPORTED" for c in result.claims)
    assert any("majority" in c.text for c in result.claims)
    assert not any("90%" in c.text for c in result.claims)
    # Fabricated-quote claim disclosed as dropped.
    assert len(result.dropped_claims) == 1
    assert "verbatim" in result.dropped_claims[0].drop_reason
    v = result.verification
    assert v.unsupported == 1
    assert v.revision_rounds == 1
    assert v.dropped == 1


def test_citation_validation_rejects_unknown_source():
    sources = [Source(id="S1", title="t", url="u", content="real text here")]
    claims = [
        Claim(text="ok", source_id="S1", quote="real text"),
        Claim(text="bad id", source_id="S99", quote="real text"),
        Claim(text="fake quote", source_id="S1", quote="invented words"),
    ]
    kept, dropped = validate_citations(claims, sources)
    assert [c.text for c in kept] == ["ok"]
    assert len(dropped) == 2


def test_critic_rejects_overstatement():
    claim = Claim(
        text="UPI accounts for 90% of all digital payments in India.",
        source_id="S1",
        quote="UPI accounts for the majority of digital payment volume in India",
    )
    verdict, reason = judge_entailment(FakeLLM(), claim)
    assert verdict == "UNSUPPORTED"
    assert "majority" in reason


class StubbornLLM(FakeLLM):
    """Critic never approves; revision never fixes. Round cap must end it."""

    def complete(self, system: str, user: str) -> str:
        if "revising claims" in system:
            return json.dumps(
                [
                    {
                        "text": "UPI processed 16.7 billion transactions in October 2026.",
                        "source_id": self._resolve_source(user, "UPI processed 16.7 billion"),
                        "quote": "UPI processed 16.7 billion transactions in October 2026",
                    }
                ]
            )
        if "CRITIC" in system and "counter-evidence" not in system:
            return json.dumps(
                {"verdict": "UNSUPPORTED", "reason": "never good enough"}
            )
        return super().complete(system, user)


def test_revision_round_cap_drops_unfixable_claims():
    result = run_research("UPI?", StubbornLLM(), FakeSearch(), mode="demo")
    assert result.claims == []
    assert result.verification.revision_rounds == 2  # cap, not infinite
    assert any(
        "Did not pass critic" in c.drop_reason for c in result.dropped_claims
    )


def test_parse_json_list_tolerates_prose_and_fences():
    assert parse_json_list('Here you go:\n```json\n["a", "b"]\n```') == ["a", "b"]
    assert parse_json_list("no json here") == []


def test_api_health_and_demo_research():
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    resp = client.post(
        "/research", json={"question": "UPI market share?", "demo": True}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "demo"
    assert len(body["claims"]) == 3
    assert body["verification"]["unsupported"] == 1
    assert len(body["dropped_claims"]) == 1
