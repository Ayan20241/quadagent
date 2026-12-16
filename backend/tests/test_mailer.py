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
