# QuadAgent — Self-Verifying Research Analyst

A multi-agent research system where **every factual claim must cite a retrieved source — and survive an adversarial critic agent that tries to disprove it** before the report is published.

> AI chatbots answer fluently but hallucinate facts and invent citations. Citation is not verification: a model can cite a real source for a claim the source never made. QuadAgent closes that gap with adversarial verification built into the pipeline.

## Live demo

- **App:** https://quadagent.vercel.app
- **API:** https://quadagent-api.onrender.com/health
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
- **LLM:** GROQ Llama 3 70B (critic runs a different model than the writer to avoid shared blind spots)
- **Search:** Tavily API
- **Database:** Supabase (Postgres + pgvector)
- **Frontend:** React + TypeScript + Tailwind CSS, live agent-activity feed via SSE
- **Deploy:** Vercel (frontend) + Render free tier (backend), Docker — zero cost

## Evaluation

QuadAgent is measured, not vibes. A 50-question benchmark compares the full pipeline against a single-model baseline on:

- **Unsupported claim rate** (headline metric)
- **Citation precision** — % of quotes verbatim in the cited source
- **Factual accuracy** vs ground truth
- **Cost + latency** per report

Results will be published here once Phase 4 completes.

## Roadmap

- [x] **Phase 1** — Skeleton pipeline: planner → retriever → writer, forced citations (demo mode works with zero keys; live mode needs GROQ + Tavily keys)
- [x] **Phase 2** — Critic agent + revision loop + verification log
- [x] **Phase 3** — Product UI: live agent room, clickable citations, history (deploy configs ready; Render + Vercel connect pending)
- [ ] **Phase 4** — Evaluation harness + benchmark results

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
