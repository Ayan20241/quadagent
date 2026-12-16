"""Watch topics auto-check + alerts (demo mode, in-memory store)."""
import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app


@pytest.fixture(autouse=True)
def memory_store(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.delenv("QUADAGENT_CRON_SECRET", raising=False)
    store._memory_watch.clear()
    yield
    store._memory_watch.clear()


def _add(client, question="What is the current market share of UPI in India?"):
    resp = client.post("/watch", json={"question": question})
    assert resp.status_code == 200
    return resp.json()["id"]


def test_watch_lifecycle_baseline_then_no_change():
    client = TestClient(app)
    topic_id = _add(client)

    listing = client.get("/watch").json()
    assert listing["alerts"] == 0
    assert listing["topics"][0]["last_checked"] is None

    first = client.post(f"/watch/{topic_id}/check?demo=true").json()
    assert first["baseline"] is True
    assert first["alert"] is False  # baseline never alerts
    assert first["result"]["claims"]

    second = client.post(f"/watch/{topic_id}/check?demo=true").json()
    assert second["baseline"] is False
    assert second["changed"] is False
    assert second["alert"] is False

    topic = client.get("/watch").json()["topics"][0]
    assert topic["last_checked"]
    assert topic["claim_count"] == len(first["result"]["claims"])
    assert topic["diff"]["changed_count"] == 0


def test_watch_change_raises_alert_and_seen_clears_it():
    client = TestClient(app)
    topic_id = _add(client)
    client.post(f"/watch/{topic_id}/check?demo=true")

    # Simulate the world changing: previous snapshot had a different claim.
    row = store._memory_watch[topic_id]
    row["last_result"]["claims"] = [
        {"text": "UPI share was 10% in an old snapshot."}]

    checked = client.post(f"/watch/{topic_id}/check?demo=true").json()
    assert checked["changed"] is True
    assert checked["alert"] is True
    assert "UPI share was 10% in an old snapshot." in checked["removed"]
    assert checked["added"]

    listing = client.get("/watch").json()
    assert listing["alerts"] == 1
    assert listing["topics"][0]["diff"]["changed_count"] >= 2

    seen = client.post(f"/watch/{topic_id}/seen").json()
    assert seen["topic"]["alert"] is False
    assert client.get("/watch").json()["alerts"] == 0


def test_watch_check_all_and_delete():
    client = TestClient(app)
    _add(client, "Question one?")
    second_id = _add(client, "Question two?")

    sweep = client.post("/watch/check-all?demo=true").json()
    assert sweep["checked"] == 2
    assert sweep["alerts"] == 0  # both baselines
    assert all(r["baseline"] for r in sweep["results"])

    assert client.delete(f"/watch/{second_id}").status_code == 200
    assert len(client.get("/watch").json()["topics"]) == 1
    assert client.delete(f"/watch/{second_id}").status_code == 404
    assert client.post("/watch/nope/check?demo=true").status_code == 404


def test_watch_check_all_cron_secret(monkeypatch):
    client = TestClient(app)
    _add(client)
    monkeypatch.setenv("QUADAGENT_CRON_SECRET", "test-secret")

    assert client.post("/watch/check-all?demo=true").status_code == 401
    assert client.post(
        "/watch/check-all?demo=true",
        headers={"X-Cron-Secret": "wrong"}).status_code == 401
    ok = client.post("/watch/check-all?demo=true",
                     headers={"X-Cron-Secret": "test-secret"})
    assert ok.status_code == 200
    assert ok.json()["checked"] == 1


def test_watch_empty_question_rejected():
    client = TestClient(app)
    assert client.post("/watch", json={"question": "  "}).status_code == 400


def test_watch_timer_due_logic_and_edit():
    client = TestClient(app)
    resp = client.post("/watch", json={"question": "Gold rate today?",
                                       "interval_hours": 6})
    assert resp.status_code == 200
    topic = resp.json()["topic"]
    assert topic["interval_hours"] == 6
    assert topic["frequency"] == "Every 6 hours"
    assert topic["due"] is True  # never checked
    topic_id = topic["id"]

    # Manual check ignores timer and resets next_check_at ~6h out.
    checked = client.post(f"/watch/{topic_id}/check?demo=true").json()
    assert checked["interval_hours"] == 6
    assert checked["next_check_at"]
    topic = client.get("/watch").json()["topics"][0]
    assert topic["due"] is False
    assert topic["next_check_at"] == checked["next_check_at"]

    # Sweep skips not-due topics.
    sweep = client.post("/watch/check-all?demo=true").json()
    assert sweep["checked"] == 0
    assert sweep["skipped_not_due"] == 1

    # Editing timer to weekly pushes next check out; summary reflects it.
    edited = client.patch(f"/watch/{topic_id}/timer",
                          json={"interval_hours": 168}).json()
    assert edited["topic"]["frequency"] == "Weekly"
    assert edited["topic"]["next_check_at"] > topic["next_check_at"]
    assert edited["topic"]["due"] is False

    # Simulate timer expiring: sweep picks it up again.
    row = store._memory_watch[topic_id]
    row["last_result"]["_watch"]["next_check_at"] = "2020-01-01T00:00:00+00:00"
    assert client.get("/watch").json()["topics"][0]["due"] is True
    sweep = client.post("/watch/check-all?demo=true").json()
    assert sweep["checked"] == 1
    assert sweep["skipped_not_due"] == 0


def test_watch_timer_validation_and_default():
    client = TestClient(app)
    assert client.post("/watch", json={"question": "Q?",
                                       "interval_hours": 3}).status_code == 400
    topic_id = _add(client)  # default daily
    topic = client.get("/watch").json()["topics"][0]
    assert topic["interval_hours"] == 24
    assert topic["frequency"] == "Daily"
    assert client.patch(f"/watch/{topic_id}/timer",
                        json={"interval_hours": 99}).status_code == 400
    assert client.patch("/watch/nope/timer",
                        json={"interval_hours": 24}).status_code == 404


def test_watch_report_returns_full_answer():
    client = TestClient(app)
    topic_id = _add(client)
    # No answer before first check.
    assert client.get(f"/watch/{topic_id}/report").status_code == 404
    client.post(f"/watch/{topic_id}/check?demo=true")
    data = client.get(f"/watch/{topic_id}/report").json()
    report = data["report"]
    assert report["question"]
    assert report["claims"] and report["sources"]
    assert "verification" in report
    assert "_watch" not in report
    assert data["topic"]["last_checked"]
    assert client.get("/watch/nope/report").status_code == 404
