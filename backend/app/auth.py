"""Authentication helpers (Supabase Auth bearer tokens).

Policy: when Supabase/accounts are configured (production), private
endpoints REQUIRE a valid signed-in user. When accounts are not
configured (local dev / demo without Supabase), a single local owner
is used so the app still works offline — there is no multi-user data
to protect in that mode. This mirrors the existing API-keys policy.
"""
import hmac
import os

from fastapi import HTTPException, Request

LOCAL_USER = {"id": "local", "email": "local"}


def bearer_token(request: Request) -> str:
    return request.headers.get("authorization", "").removeprefix("Bearer ").strip()


def optional_user(request: Request) -> dict | None:
    from app import store
    token = bearer_token(request)
    if not token:
        return None
    return store.verify_user(token)


def require_user(request: Request) -> dict:
    from app import store
    if not store.enabled():
        return dict(LOCAL_USER)
    user = optional_user(request)
    if not user or not user.get("id"):
        raise HTTPException(401, "Sign in required.")
    return user


def cron_authorized(request: Request) -> bool:
    secret = os.getenv("QUADAGENT_CRON_SECRET", "")
    if not secret:
        return False
    return hmac.compare_digest(request.headers.get("x-cron-secret", ""), secret)


def require_cron_or_user(request: Request) -> dict | None:
    """Scheduler endpoints: valid X-Cron-Secret, or a signed-in user
    (the UI's manual buttons). No secret configured + no user = 401:
    unauthenticated quota-burning sweeps are not allowed."""
    if cron_authorized(request):
        return None
    if os.getenv("QUADAGENT_CRON_SECRET", ""):
        # Secret configured: a wrong/missing secret needs a REAL
        # signed-in user — the local-dev fallback must not bypass it.
        user = optional_user(request)
        if user and user.get("id"):
            return user
        raise HTTPException(401, "Invalid or missing X-Cron-Secret.")
    return require_user(request)
