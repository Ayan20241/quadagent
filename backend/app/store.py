"""Persistence layer — Supabase REST, activated by env vars.

Without SUPABASE_URL/SUPABASE_KEY every function is a graceful no-op
(feature-flagged off). Setup: docs/SUPABASE_SETUP.md.
Tables: reports(id text pk, question text, payload jsonb, created_at),
        watch_topics(id text pk, question text, last_result jsonb,
                     last_checked timestamptz, created_at)
"""
import os
import secrets


class StoreError(RuntimeError):
    """Supabase REST failure with status + body, for diagnosis."""


def _check(resp) -> None:
    if resp.status_code >= 400:
        raise StoreError(
            f"Supabase REST {resp.status_code}: {resp.text[:300]}"
        )


def enabled() -> bool:
    return bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_KEY"))


def auth_headers(key: str) -> dict:
    """Supabase has two key generations:
    - New (2025+): sb_publishable_… / sb_secret_… — NOT JWTs. Send the
      key in the `apikey` header ONLY; `Authorization: Bearer sb_secret_…`
      is rejected because it isn't a valid JWT.
    - Legacy: anon / service_role JWTs — apikey + Bearer both work.
    """
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _client():
    import httpx

    base = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_KEY"]
    return httpx.Client(
        base_url=f"{base}/rest/v1",
        headers=auth_headers(key),
        timeout=15,
    )


def save_report(question: str, payload: dict, user_id: str | None = None,
                is_public: bool = True) -> str | None:
    if not enabled():
        return None
    report_id = secrets.token_urlsafe(9)
    row = {"id": report_id, "question": question, "payload": payload}
    if user_id:
        row.update(user_id=user_id, is_public=is_public)
    with _client() as client:
        resp = client.post("/reports", json=row, headers={"Prefer": "return=minimal"})
        if resp.status_code >= 400 and user_id:
            # user_id/is_public columns not migrated yet: degrade gracefully
            resp = client.post("/reports", json={k: row[k] for k in ("id","question","payload")},
                               headers={"Prefer": "return=minimal"})
        _check(resp)
    return report_id

def list_user_reports(user_id: str) -> list[dict]:
    if not enabled():
        return []
    with _client() as client:
        resp = client.get("/reports", params={"user_id": f"eq.{user_id}",
            "select": "id,question,created_at,is_public", "order": "created_at.desc"})
        if resp.status_code >= 400:
            return []  # columns not migrated yet
        return resp.json()

def verify_user(access_token: str) -> dict | None:
    """Validate a Supabase Auth access token server-side."""
    if not enabled() or not access_token:
        return None
    import httpx
    base = os.environ["SUPABASE_URL"].rstrip("/")
    headers = auth_headers(os.environ["SUPABASE_KEY"])
    headers["Authorization"] = f"Bearer {access_token}"
    try:
        resp = httpx.get(f"{base}/auth/v1/user", headers=headers, timeout=10)
        return resp.json() if resp.status_code == 200 else None
    except Exception:
        return None


def load_report(report_id: str) -> dict | None:
    if not enabled():
        return None
    with _client() as client:
        resp = client.get("/reports", params={"id": f"eq.{report_id}", "select": "*"})
        _check(resp)
        rows = resp.json()
    return rows[0] if rows else None


def add_watch_topic(question: str) -> str | None:
    if not enabled():
        return None
    topic_id = secrets.token_urlsafe(9)
    with _client() as client:
        resp = client.post(
            "/watch_topics",
            json={"id": topic_id, "question": question},
            headers={"Prefer": "return=minimal"},
        )
        _check(resp)
    return topic_id


def list_watch_topics() -> list[dict]:
    if not enabled():
        return []
    with _client() as client:
        resp = client.get("/watch_topics", params={"select": "*", "order": "created_at.desc"})
        _check(resp)
        return resp.json()


def update_watch_topic(topic_id: str, last_result: dict) -> None:
    if not enabled():
        return
    from datetime import datetime, timezone

    with _client() as client:
        resp = client.patch(
            "/watch_topics",
            params={"id": f"eq.{topic_id}"},
            json={
                "last_result": last_result,
                "last_checked": datetime.now(timezone.utc).isoformat(),
            },
            headers={"Prefer": "return=minimal"},
        )
        _check(resp)
