# Email alerts for watch changes (code-ready, OFF until you add a key)

When a watched question's verified claims change, QuadAgent can email
you the diff (+NEW / −GONE claims) with a link back to the Watch panel.
It is **off** until you configure a free provider — no cost either way.

## Option A — Resend (free tier, ~3 minutes)
1. Sign up free at https://resend.com (no card).
2. **API Keys → Create API Key** → copy `re_...`.
3. Render → `quadagent-api` → **Environment** → add:
   - `RESEND_API_KEY` = the key
   - `ALERT_EMAIL_TO` = your email
   - (optional) `ALERT_EMAIL_FROM` = `QuadAgent <onboarding@resend.dev>`
     — Resend's shared sender works on free tier for your own inbox.
4. Save (auto-redeploy). Next watch change emails you.

## Option B — SMTP (e.g. Brevo free tier)
Set on Render: `SMTP_HOST`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASS`,
`ALERT_EMAIL_TO`, `ALERT_EMAIL_FROM`.

## Notes
- Baseline (first) checks never email. Only real claim changes do.
- Email failure never breaks a watch check (in-app bell still alerts).
- `GET /features` shows `"email_alerts": true` once configured.
