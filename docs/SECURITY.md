# Security model (2026-12-16 hardening)

## Private vs public endpoints
- **Public:** `/health`, `/features`, `/research`, `/research/stream`,
  `/compare`, `/followup`, `/verify`, `/gallery` (opt-in public only),
  `/shared/{id}` (only when `is_public=true`), `/api/v1/*` (API key).
  Public research/verify are per-IP rate-limited.
- **Signed-in only:** `/watch*` (own topics only), `/digest`,
  `/translate`, `/upload`, `/share`, `/jobs*` (own jobs only),
  `/metrics`, `/my-reports`, `/api-keys*`.
- **Cron secret or signed-in:** `POST /watch/check-all`,
  `POST /digest/send` (`X-Cron-Secret` header).
- **Docs:** `/docs` + `/openapi.json` off unless
  `QUADAGENT_ENABLE_DOCS=1` (local dev only — never on Render).
- Auth is enforced whenever Supabase accounts are configured
  (production). Without Supabase (local/demo) a single local owner is
  used; there is no multi-user data to protect in that mode.
- Sharing is **private by default**; public is explicit opt-in.
  Legacy reports with `is_public` null are treated as private.

## Required Render env vars
| Var | Value |
|---|---|
| `QUADAGENT_CRON_SECRET` | long random string; scheduler sends `X-Cron-Secret` |
| `QUADAGENT_TRUSTED_PROXY` | `1` on Render (its proxy sets X-Forwarded-For; clients cannot reach the app directly). Leave unset anywhere clients can connect directly — XFF is then ignored and rate limits key on the real peer IP. A comma list of proxy IPs/CIDRs also works. |
| `SUPABASE_URL` / `SUPABASE_KEY` | existing; secret key server-side only |

Optional: `QUADAGENT_API_KEYS_PER_USER` (default 5),
`QUADAGENT_JOB_TTL_SECONDS` (3600), `QUADAGENT_MAX_JOBS` (200).

## SSRF policy (document URL fetch)
http/https only, ports 80/443, no embedded credentials, hostname must
resolve exclusively to globally-routable IPs (blocks localhost,
RFC1918, 169.254.169.254 metadata, CGNAT, reserved), every redirect
re-validated (max 5), 2 MB streamed cap, HTML/text only.
Residual: DNS-rebinding TOCTOU (httpx re-resolves after validation) —
accepted on the free-tier host; IP pinning is future work.

## Uploads
Auth + rate limit, streamed 10 MB cap, PDF/TXT/MD only with
extension+MIME+magic-byte checks, PDF max 60 pages / 120k chars.

## Headers / errors
nosniff, Referrer-Policy, Permissions-Policy, HSTS,
X-Frame-Options DENY + CSP frame-ancestors 'none' (except /embed).
Error responses are generic; details go to server logs only.
