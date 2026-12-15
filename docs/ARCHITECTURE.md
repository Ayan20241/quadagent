# QuadAgent architecture

Self-verifying multi-agent research: every published claim cites a retrieved
source with a verbatim quote **and** survives adversarial critic verification.
Live: https://quadagent.vercel.app · API: https://quadagent-api.onrender.com

## System diagram

```mermaid
flowchart LR
    U[User / API client / extension] --> FE[React frontend<br/>Vercel]
    FE -->|SSE stream| API[FastAPI backend<br/>Render]
    API --> RL[Rate limit<br/>per-IP sliding window]
    RL --> CACHE{Research cache<br/>LRU + TTL}
    CACHE -->|hit| FE
    CACHE -->|miss| G[LangGraph pipeline]
    G --> P[Planner<br/>sub-questions]
    P --> R[Retriever<br/>Tavily + document chunks]
    R --> SEM[Semantic ranking<br/>TF-IDF cosine]
    SEM --> W[Writer<br/>claims + verbatim quotes]
    W --> CV[Citation validation<br/>in code, not LLM]
    CV --> C[Critic panel<br/>3 models vote]
    C -->|rejected| REV[Revision loop<br/>max 2 rounds]
    REV --> W
    C -->|supported| REP[Verified report<br/>Trust Score · Courtroom]
    REP --> FE
    API --> M[/metrics · structured logs/]
    R -.-> SC[(Search cache)]
```

## Agent graph

| Agent | Model tier | Job | Failure mode it guards |
|---|---|---|---|
| Planner | fast (gpt-oss-20b) | Question → ≤5 sub-questions | One vague search missing facets |
| Retriever | — (Tavily + doc chunking) | Source store, stable IDs S1…Sn, dedupe, quality scoring, TF-IDF semantic ranking | Writer citing sources that don't exist |
| Writer | large (gpt-oss-120b) | 5–10 claims, each forced to cite source ID + verbatim quote | Uncited assertion |
| Citation check | pure code | Quote must appear verbatim (unicode-tolerant) in cited source | Fabricated quotes |
| Critic panel | 3 models, batched votes | Entailment judging + counter-evidence search; majority wins, split → NEEDS_MORE_EVIDENCE | Attribution overreach ("RBI data shows…" when quote never says RBI) |
| Revision | writer + critic feedback | Rewrite rejected claims ≤2 rounds; NEEDS_MORE_EVIDENCE triggers extra retrieval | Throwing away fixable claims |
| Finalize | pure code | Only SUPPORTED claims publish; dropped claims disclosed with reasons; confidence = panel agreement + source quality + quote specificity | Silent failure |

Key invariant: **unclear critic output never auto-passes** — it becomes
NEEDS_MORE_EVIDENCE. The summary is extractive (verified claims verbatim),
so summarisation cannot introduce unverified wording.

## Retrieval (RAG) design

- Live web search (Tavily) + user documents (PDF/URL/text, chunked) enter
  **one source store** with identical citation/critic treatment.
- **Semantic ranking:** TF-IDF cosine similarity (pure Python, in-process)
  ranks sources against question + sub-questions; writer reads the most
  relevant first; relevance score shown per source in the UI.
- Why not neural embeddings/pgvector yet: Render free tier is 512 MB —
  torch + weights break memory/cold-start, hosted embeddings break the
  zero-cost constraint. `app/semantic.py` isolates ranking behind one
  interface so pgvector can replace it without touching agents.

## Scaling & cost decisions (zero-cost constraint)

| Concern | Decision | Tradeoff |
|---|---|---|
| Hosting | Vercel Hobby + Render free | Backend sleeps (~50 s wake) |
| LLM quota | Model fallback chain on daily-cap 429, backoff on per-minute 429, friendly quota error | Slower under quota pressure |
| Repeat questions | LRU+TTL research cache (`cached` flag + UI badge) | Process-local, resets on redeploy |
| Repeat searches | Per-sub-question search cache | Same |
| Abuse | Per-IP sliding-window rate limits (6 live / 30 demo per min, env-tunable) | Shared-IP users share budget |
| Observability | `/metrics` (runs, latency p50/p95, verdict mix, cache hit rate, quota errors) + structured logs | Process-local counters |
| Persistence | Supabase-ready share links/watch topics, feature-flagged | Off until owner completes setup |
| Load | Measured demo throughput 73.7 req/s, cached path 3.7 ms avg ([LOAD_TEST.md](LOAD_TEST.md)) | Demo pipeline, not live LLM latency |

Path to production scale (documented, not claimed): Redis cache + job queue
for long runs, multiple workers, pgvector embeddings, persistent metrics.

## Benchmark methodology

`eval/run_benchmark.py` — 50 checkable questions, resumable checkpoint per
question, quota-paced chunks.

- **Baseline:** single model writes cited claims once, publishes everything
  (citation without verification — the common pattern).
- **QuadAgent:** full pipeline. Ablation arms: `no-critic` (citation check
  only), `single-judge` (one critic model), `panel` (3-model panel,
  production config) — separate checkpoints, arms never mix.
- **Headline metric:** unsupported-claim rate in the *published* answer,
  judged identically for both systems (critic entailment + verbatim citation
  validation, same retrieved sources for the baseline arm).
- **Honesty rules:** partial results labelled partial everywhere; judge
  inconsistency observed in pilot is disclosed; no number is published that
  the harness didn't measure.

Current partial result and live metrics: https://quadagent.vercel.app/benchmark

## Security

- API keys only in env (gitignored `.env` locally, Render env in prod);
  public API keys stored as SHA-256 hashes, rate-limited per key.
- Uploads capped (10 MB), extracted text only, nothing stored server-side.
- CORS allowlist via env. No user accounts yet — no credential surface.
