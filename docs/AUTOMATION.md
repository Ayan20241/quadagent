# QuadAgent automation — watch topics auto-check + alerts

Watch topics turn QuadAgent from one-shot research into monitoring:
a watched question is re-run on a schedule, its **verified claims** are
diffed against the previous snapshot, and any change raises an alert
(header bell badge + "N claims changed" in the Watch panel).

## How it works

1. Add a topic in the **Watch** panel (header bell) or via
   **Watch this question** on any report.
2. First check sets the **baseline** (never alerts — everything is new).
3. Later checks diff verified claim texts: `added` / `removed`.
   A non-empty diff sets `alert=true` until you **Mark seen**.
4. State persists in Supabase `watch_topics` (`last_checked` column;
   diff/alert inside the `last_result` jsonb under `_watch` — no schema
   migration needed). Without Supabase env it falls back to in-memory
   storage that resets on backend restart.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /watch` | Topics with diff/alert state + total `alerts` |
| `POST /watch` `{question}` | Add a topic |
| `POST /watch/{id}/check?demo=false` | Check one topic now |
| `POST /watch/check-all?demo=false` | Scheduler sweep over all topics (cap `QUADAGENT_WATCH_MAX`, default 10) |
| `POST /watch/{id}/seen` | Clear alert after viewing diff |
| `DELETE /watch/{id}` | Remove topic |

## Scheduling the sweep (the one external step)

The backend has no built-in clock (Render free tier sleeps). Any free
scheduler that can POST a URL works — pick one:

- **cron-job.org** (free): create a job, URL
  `https://quadagent-api.onrender.com/watch/check-all`, method POST,
  schedule e.g. daily 09:00 IST. First run also wakes the backend
  (~50s cold start is fine — the request waits).
- **GitHub Actions** (free): a scheduled workflow with
  `curl -X POST https://quadagent-api.onrender.com/watch/check-all`.
- **Assistant/Muse cron**: a scheduled task POSTing the same URL.

### Protecting the endpoint

Set `QUADAGENT_CRON_SECRET` in Render env and send it as header
`X-Cron-Secret: <secret>` from the scheduler. With the secret set,
unauthenticated sweeps get 401. Without it, the endpoint is allowed
but per-IP rate-limited (same limiter as research) — set the secret
before pointing a public scheduler at it, otherwise anyone can burn
your quota by calling check-all.

## Quota cost — honest numbers

One live check ≈ one live research run: planner + writer + critic
panel LLM calls (roughly 5–10 Groq requests across models, each model
capped ~100/day on free tier) plus ~4–12 Tavily searches (1,000/month
free). Practical guidance:

- **Daily sweep of ≤5 topics** ≈ sustainable on free tiers.
- Hourly sweeps or >10 topics will exhaust Groq daily caps and eat
  the Tavily month fast — the sweep caps at `QUADAGENT_WATCH_MAX`
  topics and reports `skipped`.
- `?demo=true` checks cost zero quota (sample data) — useful only
  for testing the plumbing, not real monitoring.

## Alerts today / later

Alerts surface **in-app**: bell badge count, alert banner, per-topic
"N claims changed" chip, added/removed diff view, Mark seen.
Email/push alerts are not built — they need a mail provider key
(another account step); the diff payload is already structured for it.
