"""Public API keys: hashed at rest, per-key rate limiting.

Keys are configured by env as SHA-256 hashes (comma-separated):
  QUADAGENT_API_KEY_HASHES=<sha256 hex>,<sha256 hex>
Generate one:  python -c "import secrets,hashlib; k='qa_'+secrets.token_urlsafe(24); print(k); print(hashlib.sha256(k.encode()).hexdigest())"
The plaintext key is shown to its owner once; only the hash is stored.
When no hashes are configured, the public API is disabled (503) — the
web app's own endpoints are unaffected.
"""
import hashlib
import os
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException

RATE_LIMIT = int(os.getenv("QUADAGENT_API_RATE_LIMIT", "20"))  # per hour/key
_hits: dict[str, deque] = defaultdict(deque)


def _hashes() -> set[str]:
    return {
        h.strip().lower()
        for h in os.getenv("QUADAGENT_API_KEY_HASHES", "").split(",")
        if h.strip()
    }


def require_api_key(x_api_key: str = Header(default="")) -> str:
    hashes = _hashes()
    if not hashes:
        raise HTTPException(503, "Public API not enabled on this deployment.")
    digest = hashlib.sha256(x_api_key.encode()).hexdigest()
    if digest not in hashes:
        raise HTTPException(401, "Invalid API key.")
    now = time.time()
    window = _hits[digest]
    while window and window[0] < now - 3600:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        raise HTTPException(429, f"Rate limit: {RATE_LIMIT} requests/hour/key.")
    window.append(now)
    return digest[:12]
