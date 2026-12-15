"""Phase 1 pipeline tests — all offline, fake LLM/search."""
from fastapi.testclient import TestClient

from app.agents.writer import validate_citations
from app.graph import run_research
from app.llm import FakeLLM, parse_json_list
from app.main import app
from app.models import Claim, Source
from app.search import FakeSearch


def test_demo_pipeline_end_to_end():
    result = run_research(
        "What is the current market share of UPI in India?",
        FakeLLM(),
        FakeSearch(),
        mode="demo",
    )
    assert len(result.sub_questions) == 3
    assert len(result.sources) == 2
    # Two honest claims survive; the fabricated-quote claim is dropped.
    assert len(result.claims) == 2
    assert all(c.citation_valid for c in result.claims)
    assert len(result.dropped_claims) == 1
    assert "verbatim" in result.dropped_claims[0].drop_reason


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
    assert len(body["claims"]) == 2
    assert len(body["dropped_claims"]) == 1
