# Load test — measured numbers

Scripts: `loadtest/k6.js` (k6) and `loadtest/load_test.py` (httpx fallback).
**Demo mode only** — load tests must never burn live LLM/search quota.

## Run 1 — 2026-12-16, local sandbox, single uvicorn worker

Command:
```
QUADAGENT_RATE_LIMIT_DEMO=100000 uvicorn app.main:app --port 8123
python loadtest/load_test.py --base http://localhost:8123 --users 20 --seconds 20
```
Each request used a **unique question** (research cache deliberately bypassed,
full demo pipeline: planner → retriever → semantic ranking → writer → critic
→ revision → finalize).

| Metric | Value |
|---|---|
| Concurrent users | 20 |
| Duration | 20 s |
| Successful requests | 1,473 |
| Errors | 0 |
| Throughput | **73.7 req/s** |
| Latency p50 / p95 / p99 | 266.7 ms / 334.8 ms / 354.0 ms |
| Latency avg | 270.4 ms |

Cached path (same question ×50, sequential): **avg 3.7 ms**, min 2.2 ms,
`cached: true` — the research cache turns repeat questions into ~70×
cheaper responses and zero quota spend.

## Honest scope

- Demo mode = FakeLLM/FakeSearch: measures API + pipeline overhead, **not**
  live LLM/search latency (a live run takes ~60 s, dominated by model calls
  and quota backoff — see benchmark `avg_seconds`).
- Local sandbox CPU, one worker. Render free tier will be slower and sleeps
  after inactivity (~50 s cold start).
- Rate limiter was raised for the test via env; production defaults are
  6 live + 30 demo requests/min/IP.
- Next steps for real scale numbers: multiple workers, Redis cache/queue,
  load test against a paid instance. Not claimed until measured.
