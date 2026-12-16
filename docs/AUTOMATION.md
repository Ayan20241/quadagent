# QuadAgent automation — watch topics auto-check + alerts

Watch topics turn QuadAgent from one-shot research into monitoring:
a watched question is re-run on a schedule, its **verified claims** are
diffed against the previous snapshot, and any change raises an alert
(header bell badge + "N claims changed" in the Watch panel).

## How it works

1. Add a topic in the **Watch** panel (header bell) or via
   **Watch this question** on any report. Pick its **timer** on add
   (Every 6 hours / Daily / Every 2 days / Weekly) and edit it anytime
   from the topic card. **View answer** opens the full latest verified
   report; **Delete** asks for confirmation first.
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
| `POST /watch` `{question, interval_hours}` | Add a topic with timer (6/24/48/168, default 24) |
| `PATCH /watch/{id}/timer` `{interval_hours}` | Edit a topic's timer |
| `GET /watch/{id}/report` | Full latest verified report (the answer) |
| `POST /watch/{id}/check?demo=false` | Check one topic now |
| `POST /watch/check-all?demo=false` | Scheduler sweep over **due** topics only (timer reached or never checked; cap `QUADAGENT_WATCH_MAX`, default 10; reports `skipped_not_due`) |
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
`X-Cron-Secret: <secret>` from the scheduler. Since the 2026-12-16
security hardening there is **no unauthenticated sweep**: a valid
cron secret or a signed-in user is always required, secret configured
or not — anything else gets 401. That means the scheduler must hold
the same secret value as Render; a scheduler that cannot send the
header (or does not know the value) will fail with 401 and no topics
will be checked.

## Timer semantics

Each topic stores `interval_hours` + `next_check_at` in
`last_result._watch`. The sweep only checks **due** topics; a manual
**Check now** ignores the timer and resets `next_check_at` to
now + interval. Editing the timer recomputes next check from
`last_checked`.

**Granularity limit, plainly:** a timer can only fire when a sweep
runs. With the current daily ~09:50 IST Assistant-cron sweep, an
"Every 6 hours" topic is effectively checked once a day (it will
always be due at sweep time). True 6-hour checks need the sweep itself
scheduled every 6 hours — and that multiplies quota (below).

## Quota cost — honest numbers

One live check ≈ one live research run: planner + writer + critic
panel LLM calls (roughly 5–10 Groq requests across models, each model
capped ~100/day on free tier) plus ~4–12 Tavily searches (1,000/month
free). Practical guidance:

- **Daily sweep of ≤5 topics** ≈ sustainable on free tiers.
- Per timer: **Every 6 hours = 4 live runs/day/topic** (only if the
  sweep runs that often) — two such topics ≈ 8 runs/day, near Groq
  free caps. Daily = 1/day, Every 2 days = 0.5/day, Weekly ≈ 0.14/day.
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


## Email alerts + digest (2026-12-16 mega-build)
- Claim-change emails: code-ready, OFF until a free Resend/SMTP key is
  set — exact steps in [EMAIL_ALERTS.md](EMAIL_ALERTS.md).
- `GET /digest` + [/digest](https://quadagent.vercel.app/digest) page:
  latest verified answer per watch topic. `POST /digest/send`
  (cron-secret) emails it once mail is configured.
- Benchmark auto-chunks: [benchmark-workflow.yml](benchmark-workflow.yml)
  — paste into `.github/workflows/benchmark.yml` + add GROQ/TAVILY
  secrets (workflow scope, same as CI activation). Until then the
  Assistant cron advances chunks quota-paced.

## Paid items — Maalik's decisions only (not done)
- Chrome Web Store listing: $5 one-time developer account.
- Custom domain: registrar cost. Neither is required; everything
  above runs at zero cost.
