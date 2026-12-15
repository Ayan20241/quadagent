# Self-Verifying Research Analyst — Project Spec

> **Status (2026-12-16):** Built and live at https://quadagent.vercel.app
> (backend https://quadagent-api.onrender.com), zero cost. Phases 1-5
> complete: pipeline, critic panel, redesigned UI, eval harness with
> public benchmark page (run in progress, partial results labelled),
> follow-ups, document research, confidence scores, source scoring,
> export, Hindi, public API, browser extension. Shareable links/watch
> topics are code-complete behind Supabase env vars
> (docs/SUPABASE_SETUP.md).

**Name:** QuadAgent
**Owner:** Ayan Ansari
**One-liner:** A multi-agent research system where every factual claim in the final report must cite a retrieved source — and survive an adversarial critic agent that tries to disprove it.

---

## 1. Problem Statement

AI chatbots answer research questions fluently but unreliably. They hallucinate facts, invent citations, and present wrong information with total confidence. A user who trusts the output — a student, journalist, analyst, or business — can make decisions on fabricated evidence, and manually verifying every claim defeats the purpose of using AI at all. Single-model systems have no internal check: the same model that generates a claim is the one "confident" about it. Existing tools (ChatGPT Deep Research, Perplexity) attach citations, but citation is not verification — a model can cite a real source for a claim the source never made.

**Objective:** Build a system of specialized agents (planner, retriever, writer, critic) that collaborates to produce a research report in which every factual claim is backed by a retrieved source and has survived an adversarial verification pass — and prove, with a measured evaluation, that it produces fewer unsupported claims than a single-model baseline.

**Who it serves:** Anyone doing research where being wrong has a cost — analysts, students, journalists, product teams, legal/medical researchers.

---

## 2. System Architecture

```
User question
     │
     ▼
┌──────────┐   sub-questions    ┌────────────┐
│ PLANNER  │ ─────────────────▶ │ RETRIEVER  │──▶ web search + fetch + chunk + embed
└──────────┘                    └─────┬──────┘
                                      │ sources (with IDs)
                                      ▼
                                ┌──────────┐   draft + claims[] each with source_id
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

### Agent contracts

**Planner**
- Input: user question
- Output: 3–7 sub-questions, each tagged with what kind of evidence would answer it
- Rule: sub-questions must be independently searchable

**Retriever**
- Input: sub-questions
- Output: source store — each source gets an ID, URL, title, fetched text chunks, retrieval timestamp
- Tools: search API (Tavily or Serper), page fetcher, chunker, embeddings + vector search (pgvector)
- Rule: the writer may only cite source IDs that exist in this store. No source ID = claim is automatically invalid.

**Writer**
- Input: question + source store
- Output: structured draft = list of claims, each claim = {text, source_ids[], quote} where `quote` is the exact supporting passage copied from the source
- Rule: every factual sentence is a claim. Opinions/synthesis must be labeled as analysis, not fact.

**Critic** (the core of the project)
- Input: claims + source store
- For each claim, three checks:
  1. **Entailment** — does the quoted passage actually support the claim? (LLM judge with strict prompt, or NLI model)
  2. **Counter-evidence** — search for sources that contradict the claim; if found, flag conflict
  3. **Citation validity** — does the source exist, is the quote verbatim, is the source credible/recent enough?
- Output per claim: `SUPPORTED` / `UNSUPPORTED` / `CONTRADICTED` / `NEEDS_MORE_EVIDENCE`, with a reason
- Loop: unsupported/contradicted claims go back to the writer (revise or drop); needs-more-evidence goes back to the retriever. Max 2 revision rounds, then the claim is dropped and the drop is disclosed in the report.

**Final report**
- Clean report with inline citations linking to sources
- Verification log appendix: claims checked, claims dropped, conflicts found — this transparency is the product's differentiator

### Orchestration
- State machine over a shared run state (question, sub-questions, sources, claims, verdicts, round number)
- Hard limits: max rounds, max searches, max tokens/cost per run — enforced in code, not prompts
- Every agent step logged (inputs, outputs, latency, token cost) for tracing and debugging

---

## 3. Tech Stack (built on your existing skills)

| Layer | Choice | Why |
|---|---|---|
| Backend | **FastAPI (Python)** | Your strongest backend; async fits agent calls |
| Orchestration | **LangGraph** | Industry-standard agent graph framework; state, loops, checkpoints built in |
| LLM | **GROQ Llama 3 70B** (you've used it in DevDock) + fallback model | Fast + cheap for many agent calls; critic can use a different model than writer to reduce shared blind spots |
| Search | **Tavily** or Serper API | Built for LLM retrieval; free tiers exist |
| Database | **Supabase (Postgres + pgvector)** | You know it; vectors + relational in one place |
| Queue/cache | Redis (Upstash free tier) | Long-running research jobs, search-result caching |

**Frontend palette (locked 2026-12-15):** Charcoal-navy `#10141C` background, navy `#1A2240` cards, slate `#3A4F6E` borders, bright teal `#5ECDC8` accent, white text. Dark, minimal, two-colour discipline (dark base + teal accent).

| Frontend | **React + TypeScript + Tailwind** | Your stack; live agent-activity feed via WebSocket/SSE |
| Auth | Google OAuth + JWT | Same pattern as Locora/DevDock |
| Deploy | Vercel (frontend) + Render free tier (backend) + Docker — zero-cost constraint: all services on free tiers | Free/cheap, production-shaped |
| Observability | LangSmith or custom trace table | Per-run cost, latency, verdict stats |

**Key UI idea:** a live "agent room" view — watch planner → retriever → writer → critic work in real time, see claims get accepted/rejected with reasons. This demo moment is what makes the project memorable in interviews and on LinkedIn.

**Design language (Maalik's direction, 2026-12-15): minimal like Locora, elegant colour scheme** — light, editorial, calm; not a dark dev-tool dashboard. Fraunces serif for headings + Plus Jakarta Sans for body.

Minimal editorial style like Locora, but a **different colour scheme** (Maalik's direction):

| Role | Colour |
|---|---|
| Canvas | Porcelain `#FAF9F6` |
| Primary | Ink navy `#16283F` |
| Accent (sparing) | Muted copper `#B0764A` — citation chips, trust bar, active states |
| Soft surface | Pale slate `#EEF1F5` |
| Hairline borders | `#E3E6EB` |
| Ink / muted text | `#1C2333` / `#5D6675` |
| Verdicts | Supported `#2E7D5B` · Needs evidence `#B7791F` · Dropped `#A4443C` (all muted) |

---

## 4. Data Model (core tables)

- `runs` — id, user_id, question, status, started_at, finished_at, total_cost, model_config
- `sources` — id, run_id, url, title, fetched_at, chunks (or chunk table), credibility_score
- `claims` — id, run_id, text, quote, source_ids[], status, round
- `verdicts` — id, claim_id, verdict, reason, counter_source_ids[], created_at
- `reports` — id, run_id, final_markdown, verification_log (jsonb)

---

## 5. Evaluation Harness (this is what makes it resume-grade)

Most student AI projects can't answer "how do you know it works?" You will.

**Benchmark:** 50 research questions with checkable answers. Sources: FEVER dataset claims, HotpotQA, or hand-built questions with known facts (mix of easy, tricky, and "commonly hallucinated" topics).

**Two systems compared on the same questions:**
1. **Baseline:** single LLM call, "research this and cite sources"
2. **QuadAgent:** full multi-agent pipeline

**Metrics:**
- **Unsupported claim rate** — % of factual claims not supported by their cited source (judged by entailment check + spot human review). *This is your headline number.*
- **Citation precision** — % of citations where the quote exists verbatim in the source
- **Factual accuracy** — % of final answers matching ground truth
- **Cost + latency per report** — so you can discuss trade-offs like an engineer

**Target resume line:** "Reduced unsupported claims from X% (single-model baseline) to Y% via adversarial critic verification, measured on a 50-question benchmark."

Run the eval as a script (`eval/run_benchmark.py`) that outputs a results table — commit the results to the repo README.

---

## 6. MVP Roadmap

**Phase 1 — Skeleton (Week 1)**
- FastAPI + LangGraph pipeline: planner → retriever → writer, no critic yet
- Tavily search + source store with IDs; writer forced to cite source IDs with quotes
- CLI or minimal UI to run a question end-to-end

**Phase 2 — The Critic (Week 2)**
- Entailment check + citation validity check per claim
- Revision loop with round limits; dropped-claim disclosure
- Verification log in the report

**Phase 3 — Product surface (Week 3)**
- React UI: submit question, live agent-activity feed (SSE), final report with clickable citations, verification log view
- Auth, run history, per-run cost display
- Deploy live

**Phase 4 — Evaluation (Week 4)**
- 50-question benchmark, baseline vs QuadAgent, results table in README
- Counter-evidence search in the critic
- Polish: README with architecture diagram, demo video/GIF, LinkedIn post

**Stretch (only after MVP is live):** PDF/document upload as sources, multi-model critic panel (2–3 critics vote), claim-level confidence scores, export to PDF/Notion, public API.

---

## 7. Risks & Pitfalls (know these before interviews)

- **Critic = same model as writer** → shared blind spots. Mitigation: different model or temperature for critic; strict entailment prompt.
- **Cost explosion** → many agent calls per report. Mitigation: hard token/search budgets per run, caching, cheaper model for planner/retriever steps.
- **Infinite revision loops** → hard round caps in code.
- **Fake quotes** → writer invents a quote that isn't in the source. Mitigation: verbatim string check against fetched text — cheap and deterministic. Do this in code, not with an LLM.
- **Search quality** → garbage sources in, garbage verified out. Mitigation: domain credibility scoring, recency checks.

---

## 8. Resume Bullets This Earns You

- Built QuadAgent, a multi-agent research system (planner/retriever/writer/critic) where every claim must cite a retrieved source and survive adversarial verification before publication.
- Reduced unsupported claims from X% to Y% vs a single-model baseline on a 50-question benchmark; citation precision Z%.
- Orchestrated agent loops with LangGraph + FastAPI; live agent-activity UI in React/TypeScript; deployed with per-run cost/latency tracing.

*(Fill X/Y/Z from your real eval results — never invent them.)*

---

## 9. Interview Talking Points

- Why citation ≠ verification, and how entailment checking closes the gap
- How you bounded cost/latency (budgets, caching, model routing)
- How the eval harness works and what its limits are (judge bias, benchmark size)
- Failure modes you found: fake quotes, critic blind spots, contradictory sources — and what you did about each
