from app.graph import stream_research
from app.llm import FakeLLM
from app.search import FakeSearch
def test_claims_stream_before_result():
    events=list(stream_research("UPI share?", FakeLLM(), FakeSearch(), mode="demo"))
    types=[e["type"] for e in events]
    assert "claims" in types and types.index("claims") < types.index("result")
    claims=[e for e in events if e["type"]=="claims"][0]["claims"]
    assert claims and claims[0]["text"] and claims[0]["source_id"]
