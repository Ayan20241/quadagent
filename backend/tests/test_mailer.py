from app import mailer

def test_unconfigured_is_graceful_noop(monkeypatch):
    for k in ("ALERT_EMAIL_TO", "RESEND_API_KEY", "SMTP_HOST"):
        monkeypatch.delenv(k, raising=False)
    assert mailer.configured() is False
    assert mailer.send_alert("Gold rate?", ["new"], []) is False

def test_fake_transport_receives_diff():
    sent = []
    ok = mailer.send_alert("Gold rate?", ["₹7,500/g"], ["₹7,400/g"],
                           _transport=lambda s, b: sent.append((s, b)))
    assert ok and "Gold rate" in sent[0][0]
    assert "+ NEW: ₹7,500/g" in sent[0][1] and "- GONE: ₹7,400/g" in sent[0][1]

def test_transport_failure_never_raises():
    def boom(s, b): raise RuntimeError("smtp down")
    assert mailer.send_alert("Q", ["a"], [], _transport=boom) is False

def test_digest_endpoint_lists_topics():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.get("/digest")
    assert r.status_code == 200 and "items" in r.json()
    r2 = c.post("/digest/send")
    assert r2.status_code == 200  # graceful when email unconfigured

def test_deep_budgets_larger():
    from app.config import Budgets
    d, s = Budgets(True), Budgets(False)
    assert d.max_sub_questions > s.max_sub_questions
    assert d.max_sources_per_question > s.max_sources_per_question
    assert d.max_claims > s.max_claims

def test_templates_reframe_verified_claims_only():
    from app.graph import _summary
    from app.models import Claim
    claims = [Claim(text="UPI share is 83%.", source_id="S1", quote="83%"),
              Claim(text="Growth continues.", source_id="S1", quote="growth")]
    assert _summary(claims, "market").startswith("MARKET BRIEF")
    assert "83%" in _summary(claims, "market")
    assert _summary(claims, "exam").startswith("EXAM NOTES")
    assert _summary(claims, "news").startswith("NEWS SUMMARY")
    assert _summary([], "market") == ""

def test_multi_document_sources_badged_per_doc():
    from app.main import ResearchRequest, DocumentItem, _document
    req = ResearchRequest(question="compare", documents=[
        DocumentItem(text="Alpha revenue grew 10 percent in 2025. " * 8, title="Alpha.pdf"),
        DocumentItem(text="Beta revenue grew 20 percent in 2025. " * 8, title="Beta.pdf")])
    sources = _document(req)
    kinds = {s.quality_kind for s in sources}
    assert "doc:Alpha.pdf" in kinds and "doc:Beta.pdf" in kinds

def test_compare_demo_side_by_side():
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).post("/compare", json={
        "question_a": "UPI share?", "question_b": "Card share?", "demo": True})
    assert r.status_code == 200
    d = r.json()
    assert d["a"]["claims"] and d["b"]["claims"] and d["rows"]

def test_gallery_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).get("/gallery")
    assert r.status_code == 200 and "items" in r.json()

def test_api_key_generate_use_revoke(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    created = c.post("/api-keys", json={"label": "test"}).json()
    assert created["key"].startswith("qa_")
    r = c.post("/api/v1/verify", json={"statement": "UPI share is 83%", "demo": True},
               headers={"X-API-Key": created["key"]})
    assert r.status_code == 200
    assert c.delete(f"/api-keys/{created['id']}").status_code == 200
    r2 = c.post("/api/v1/verify", json={"statement": "x", "demo": True},
                headers={"X-API-Key": created["key"]})
    assert r2.status_code in (401, 503)
