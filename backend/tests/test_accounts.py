from app import store
def test_verify_user_no_token():
    assert store.verify_user("") is None
def test_save_report_graceful_without_env(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False); monkeypatch.delenv("SUPABASE_KEY", raising=False)
    assert store.save_report("q", {}, user_id="u1", is_public=False) is None
    assert store.list_user_reports("u1") == []
