<p align="center">
  <img src="frontend/public/logo.png" alt="QuadAgent — Shield-Q logo" width="140" />
</p>

# QuadAgent — Self-Verifying Research Analyst

[![CI](https://github.com/Ayan20241/quadagent/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayan20241/quadagent/actions/workflows/ci.yml)

A multi-agent research system where **every factual claim must cite a retrieved source — and survive an adversarial critic agent that tries to disprove it** before the report is published.

> AI chatbots answer fluently but hallucinate facts and invent citations. Citation is not verification: a model can cite a real source for a claim the source never made. QuadAgent closes that gap with adversarial verification built into the pipeline.

## Live demo

- **App:** https://quadagent.vercel.app
- **API:** https://quadagent-api.onrender.com/health
- **Benchmark:** https://quadagent.vercel.app/benchmark · **Metrics:** https://quadagent.vercel.app/metrics
- **Story:** [Citation is not verification](docs/BLOG_POST.md) · [2-min demo script](docs/DEMO_SCRIPT.md)
- Free-tier note: the API sleeps after inactivity (first request can take
  ~50s) and daily LLM/search quotas cap live runs; demo mode always works.

## How it works

```
User question
     │
     ▼
┌──────────┐   sub-questions    ┌────────────┐
│ PLANNER  │ ─────────────────▶ │ RETRIEVER  │──▶ web search + fetch + chunk + embed
└──────────┘                    └─────┬──────┘
                                      │ sources (with IDs)
                                      ▼
                                ┌──────────┐   draft claims, each with source_id + quote
                                │  WRITER  │ ──────────────────────────────┐
                                └──────────┘                               ▼
                                      ▲                            ┌──────────┐
                                      │ revise / drop claims       │  CRITIC  │
                                      └────────────────────────────│ verdicts │
                                                                   └─────┬────┘
                                                                         │ all claims pass
                                                                         ▼
                                                              Final report + citations
                                                              + verification log
```

- **Planner** — breaks the question into independently searchable sub-questions
- **Retriever** — builds a source store; every source gets an ID. The writer may only cite IDs that exist.
- **Writer** — drafts claims, each with a source ID and the exact supporting quote
- **Critic** — checks every claim three ways: entailment (does the quote support it?), counter-evidence search, and citation validity (verbatim quote check in code, not by LLM). Failed claims are revised or dropped — and drops are disclosed in the report.

## Tech stack

- **Backend:** FastAPI (Python) + LangGraph agent orchestration
- **LLM:** GROQ (writer on gpt-oss-120b; critic is a 3-model panel —
  gpt-oss-20b + gpt-oss-120b + qwen3.8-27b voting, with a fallback chain
  around free-tier per-model daily caps)
- **Search:** Tavily API
- **Database:** Supabase (optional; enables shareable links + watch
  topics — see [docs/SUPABASE_SETUP.md](docs/SUPABASE_SETUP.md))
- **Frontend:** React + TypeScript + Tailwind CSS, live agent-activity feed via SSE
- **Deploy:** Vercel (frontend) + Render free tier (backend), Docker — zero cost

## Evaluation

QuadAgent is measured, not vibes. A 50-question benchmark compares the full pipeline against a single-model baseline on:

- **Unsupported claim rate** (headline metric)
- **Citation precision** — % of quotes verbatim in the cited source
- **Factual accuracy** vs ground truth
- **Cost + latency** per report

| System | Unsupported claims (published) | Rate |
|---|---|---|
| Single-model baseline (citation, no verification) | 57 / 161 | **35.4%** |
| QuadAgent (adversarial critic pipeline) | 10 / 127 | **7.9%** |

**Partial: 23 of 50 questions** (2026-12-19 chunk completed questions
19–23; remaining 27 quota-paced, resumable harness, checkpointed per
question). Live results:
https://quadagent.vercel.app/benchmark — partial numbers are labelled
partial, never dressed up. Ablation arms (`no-critic`, `single-judge`,
`panel`) are built into the harness; ablation runs pending quota.

## Features

- **Adversarial verification** — verbatim-quote citation check in code,
  multi-model critic panel, counter-evidence search, revision loop,
  dropped claims disclosed
- **Claim confidence scores** — panel agreement + source quality + quote
  specificity, per claim
- **Source quality scoring** — domain/recency trust badges
- **Follow-up chat** — answers only from verified claims, with citations
- **Document research** — PDF upload, URL fetch, or pasted text joins
  the source store under the same verification
- **Single-claim verification** — `/?verify=<statement>` deep link +
  browser extension ([extension/](extension/README.md))
- **Export** — Markdown download, print/PDF; **Hindi** report toggle
- **Run stats** — latency, LLM calls, searches, models per report
- **Public API** — `POST /api/v1/research`, `POST /api/v1/verify` with
  `X-API-Key` (SHA-256 hashes in `QUADAGENT_API_KEY_HASHES` env,
  20 req/hour/key; disabled until configured)
- **Shareable report links + watch topics** — code-complete, activates
  with Supabase env vars ([setup guide](docs/SUPABASE_SETUP.md))
- **Hybrid retrieval** — TF-IDF + 384-d embedding ranking, Wikipedia/arXiv
  routing, source-type badges; **accounts, job queue, streaming claims,
  eval-gated CI, cost/latency dashboard** at [/metrics](https://quadagent.vercel.app/metrics)
- **Semantic retrieval** — TF-IDF cosine ranking of web + document sources
  against sub-questions, relevance score per source (pure Python, zero
  cost; [why not neural embeddings yet](docs/ARCHITECTURE.md#retrieval-rag-design))
- **Caching** — LRU+TTL research cache (repeat questions served in ~4 ms,
  zero quota) + per-sub-question search cache
- **Rate limiting** — per-IP sliding window protecting shared free-tier quota
- **Observability** — public [`/metrics`](https://quadagent-api.onrender.com/metrics)
  (runs, latency p50/p95, verdict mix, cache hit rate, quota errors) +
  structured request logging; live panel on the benchmark page
- **Dark/light themes, Claim Courtroom UI, Trust Score, verification
  replay, PDF/Word/Markdown export, follow-up window**
- **Watch automation** — per-topic timers (6h/daily/2-day/weekly),
  claim-diff alerts (bell badge), View answer, email alerts code-ready
  ([docs/EMAIL_ALERTS.md](docs/EMAIL_ALERTS.md)), scheduled
  [research digest](https://quadagent.vercel.app/digest)
- **Compare mode** — two topics side-by-side verified +
  [claim comparison table](https://quadagent.vercel.app/compare)
- **Deep research mode** — ~2× budgets (sub-questions/sources/claims)
  with quota warning; **report templates** (market brief / exam notes /
  news summary)
- **Multi-document + image OCR** — attach up to 6 PDFs/texts/images,
  per-document source badges, cross-check claims between documents;
  image/chart text extracted free client-side (tesseract.js)
- **Citation graph** — SVG claims↔sources map; **voice ask** +
  **read report aloud** (browser speech, free)
- **Public gallery** — opt-in publish on share
  ([/gallery](https://quadagent.vercel.app/gallery));
  **embed widget** ([/embed](https://quadagent.vercel.app/embed) +
  iframe snippet); **API keys UI**
  ([/api-keys](https://quadagent.vercel.app/api-keys), hashed, shown once)
- **Every backend capability has a frontend** — standalone
  [claim checker](https://quadagent.vercel.app/verify) (14-language claim
  translation on reports), [status & feature flags](https://quadagent.vercel.app/status)
  with honest pending labels, [API docs](https://quadagent.vercel.app/api-docs),
  [extension install](https://quadagent.vercel.app/extension), digest
  email-send + live email-alert status
- **Load-tested** — 73.7 req/s demo pipeline, 0 errors
  ([measured numbers](docs/LOAD_TEST.md))

Architecture, scaling tradeoffs and benchmark methodology:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Roadmap

- [x] **Phase 1** — Skeleton pipeline: planner → retriever → writer, forced citations (demo mode works with zero keys; live mode needs GROQ + Tavily keys)
- [x] **Phase 2** — Critic agent + revision loop + verification log
- [x] **Phase 3** — Product UI + deploy (Vercel + Render, zero cost, live)
- [x] **Phase 4** — Evaluation harness + public benchmark page (run in
  progress, resumable across free-tier quota days)
- [x] **Phase 5** — Critic panel, confidence, source scoring, follow-ups,
  documents, export, Hindi, public API, browser extension, frontend redesign
- [x] **Phase 6** — Elevation: semantic retrieval, caching, rate limiting,
  observability, benchmark ablations, load test, architecture docs
- [x] **Phase 7** — Supabase live (shareable links + watch topics verified),
  CI green, Shield-Q identity, dark/light themes
- [x] **Phase 8** — Google-level elevation: hybrid embeddings retrieval,
  accounts UI, job queue, streaming claims, eval gate in CI, cost/latency
  dashboard (/metrics), Wikipedia+arXiv multi-source, benchmark taxonomy,
  Redis code-ready. Benchmark 23/50 partial, quota-paced

Full spec: [docs/SPEC.md](docs/SPEC.md)

## License

MIT

## Running locally (Phase 1)

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# Demo mode — no API keys needed
.venv/bin/python cli.py "What is the current market share of UPI in India?" --demo

# Live mode — copy .env.example to .env, add GROQ_API_KEY and TAVILY_API_KEY
.venv/bin/python cli.py "your research question"

# API server
.venv/bin/uvicorn app.main:app --reload   # POST /research {"question": "..."}

# Tests
.venv/bin/python -m pytest tests/ -q
```

## Running the frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, expects backend on :8000
```

Deploy (zero cost): backend on Render free tier via `render.yaml`
(set `GROQ_API_KEY`, `TAVILY_API_KEY`, `QUADAGENT_CORS_ORIGINS`),
frontend on Vercel with root directory `frontend`
(set `VITE_API_BASE` to the Render URL).
