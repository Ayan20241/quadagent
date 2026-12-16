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
                is_public: bool = False) -> str | None:
    """Private by default. user_id + is_public are ALWAYS saved —
    the old bug saved them only for signed-in users and silently
    dropped them on schema error, making 'private' reports public.
    Missing columns now fail loudly with the migration to run."""
    if not enabled():
        return None
    report_id = secrets.token_urlsafe(9)
    row = {"id": report_id, "question": question, "payload": payload,
           "user_id": user_id, "is_public": bool(is_public)}
    with _client() as client:
        resp = client.post("/reports", json=row, headers={"Prefer": "return=minimal"})
        if resp.status_code >= 400:
            raise StoreError(
                "reports.user_id/is_public columns missing — run the "
                "SQL in docs/SUPABASE_SETUP.md (security migration).")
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


# In-memory watch store: fallback when Supabase env is absent (local/demo).
# Process-local — topics vanish on restart, same tradeoff as cache/jobs.
_memory_watch: dict[str, dict] = {}


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def add_watch_topic(question: str, interval_hours: int = 24,
                    user_id: str | None = None) -> str:
    topic_id = secrets.token_urlsafe(9)
    # Timer lives in last_result._watch (jsonb) — no schema migration.
    # next_check_at None = never checked = due on the next sweep.
    initial = {"_watch": {"interval_hours": interval_hours,
                          "next_check_at": None,
                          "alert": False, "seen": True}}
    if not enabled():
        _memory_watch[topic_id] = {
            "id": topic_id, "question": question, "last_result": initial,
            "last_checked": None, "created_at": _now_iso(),
            "user_id": user_id,
        }
        return topic_id
    with _client() as client:
        row = {"id": topic_id, "question": question, "last_result": initial}
        if user_id:
            row["user_id"] = user_id
        resp = client.post("/watch_topics", json=row,
                           headers={"Prefer": "return=minimal"})
        if resp.status_code >= 400 and user_id:
            # user_id column not migrated: fail loudly with the fix,
            # never silently save an unowned (invisible) topic.
            raise StoreError(
                "watch_topics.user_id column missing — run the SQL in "
                "docs/SUPABASE_SETUP.md (security migration), then retry.")
        _check(resp)
    return topic_id


def list_watch_topics(user_id: str | None = None) -> list[dict]:
    """All topics (user_id=None, scheduler/internal) or one owner's.
    Legacy topics with no user_id belong to nobody: hidden from every
    user list (not deleted) until claimed via the SQL in
    docs/SUPABASE_SETUP.md. Filtering in Python keeps this working
    before the user_id column migration runs."""
    if not enabled():
        rows = sorted(_memory_watch.values(),
                      key=lambda t: t.get("created_at") or "", reverse=True)
    else:
        with _client() as client:
            resp = client.get("/watch_topics", params={"select": "*", "order": "created_at.desc"})
            _check(resp)
            rows = resp.json()
    if user_id is None:
        return rows
    return [t for t in rows if t.get("user_id") == user_id]


def get_watch_topic(topic_id: str) -> dict | None:
    for topic in list_watch_topics():
        if topic.get("id") == topic_id:
            return topic
    return None


def update_watch_topic(topic_id: str, last_result: dict,
                       meta: dict | None = None) -> None:
    """Persist a check: result snapshot + diff/alert meta embedded under
    ``_watch`` in the last_result jsonb (no schema migration needed),
    last_checked in its own column."""
    payload = dict(last_result)
    if meta is not None:
        payload["_watch"] = meta
    checked_at = _now_iso()
    if not enabled():
        row = _memory_watch.get(topic_id)
        if row is not None:
            row["last_result"] = payload
            row["last_checked"] = checked_at
        return
    with _client() as client:
        resp = client.patch(
            "/watch_topics",
            params={"id": f"eq.{topic_id}"},
            json={"last_result": payload, "last_checked": checked_at},
            headers={"Prefer": "return=minimal"},
        )
        _check(resp)


def mark_watch_seen(topic_id: str) -> bool:
    """Clear the alert flag after the user views the diff."""
    topic = get_watch_topic(topic_id)
    if not topic:
        return False
    last = dict(topic.get("last_result") or {})
    meta = dict(last.get("_watch") or {})
    meta.update(alert=False, seen=True)
    last["_watch"] = meta
    if not enabled():
        row = _memory_watch.get(topic_id)
        if row is not None:
            row["last_result"] = last
        return True
    with _client() as client:
        resp = client.patch(
            "/watch_topics",
            params={"id": f"eq.{topic_id}"},
            json={"last_result": last},
            headers={"Prefer": "return=minimal"},
        )
        _check(resp)
    return True


def update_watch_meta(topic_id: str, updates: dict) -> bool:
    """Patch keys inside last_result._watch without touching the result."""
    topic = get_watch_topic(topic_id)
    if not topic:
        return False
    last = dict(topic.get("last_result") or {})
    meta = dict(last.get("_watch") or {})
    meta.update(updates)
    last["_watch"] = meta
    if not enabled():
        row = _memory_watch.get(topic_id)
        if row is not None:
            row["last_result"] = last
        return True
    with _client() as client:
        resp = client.patch(
            "/watch_topics",
            params={"id": f"eq.{topic_id}"},
            json={"last_result": last},
            headers={"Prefer": "return=minimal"},
        )
        _check(resp)
    return True


def delete_watch_topic(topic_id: str) -> bool:
    if not enabled():
        return _memory_watch.pop(topic_id, None) is not None
    with _client() as client:
        resp = client.delete(
            "/watch_topics",
            params={"id": f"eq.{topic_id}"},
            headers={"Prefer": "return=minimal"},
        )
        _check(resp)
    return True


def list_gallery(limit: int = 30) -> list[dict]:
    """Opt-in public gallery: reports whose payload has _gallery=true."""
    if not enabled():
        return []
    with _client() as client:
        resp = client.get("/reports", params={
            "select": "id,question,payload,created_at,is_public",
            "order": "created_at.desc", "limit": "100"})
        if resp.status_code >= 400:
            return []
        rows = resp.json()
    out = []
    for r in rows:
        payload = r.get("payload") or {}
        if payload.get("_gallery") and r.get("is_public") is True:
            out.append({"id": r["id"], "question": r["question"],
                        "summary": payload.get("summary", ""),
                        "claims": len(payload.get("claims", [])),
                        "created_at": r.get("created_at")})
        if len(out) >= limit:
            break
    return out
