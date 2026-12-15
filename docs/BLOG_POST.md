# Citation is not verification: building QuadAgent

AI research tools cite sources. That sounds trustworthy — until you check
whether the cited source actually says what the claim says. In our first
live run, a model wrote "RBI data shows UPI accounted for 83.7%…" citing a
quote that never mentioned RBI. The citation was real. The claim was not.

QuadAgent is a multi-agent research system built around one rule:
**no claim ships unverified.**

## Architecture
Four agents orchestrated as a LangGraph state machine:
- **Planner** splits the question into sub-questions.
- **Retriever** collects web (Tavily), Wikipedia and arXiv sources (routed
  by question type), plus user documents; hybrid TF-IDF + 384-d embedding
  ranking orders the source store.
- **Writer** drafts claims forced to cite a source ID + verbatim quote.
  Citation validity is checked in code — fabricated quotes are dropped
  before any model sees them.
- **Critic** — a 3-model panel voting on entailment, plus counter-evidence
  search. Rejected claims loop back for revision (max 2 rounds);
  unfixable claims are dropped **and disclosed**.

## Measurement, honestly
50-question benchmark, same sources and judge for both arms. Partial
results (5/50, quota-paced): single-model baseline 40.5% unsupported
claims in the published answer vs QuadAgent 6.2%. Small sample — numbers
will move; the harness is resumable and public at /benchmark, with error
taxonomy and ablation arms (no-critic / single-judge / panel).

## Engineering tradeoffs (zero cost)
- Render free (512MB) ruled out torch embeddings → signed feature-hashing
  embeddings, pgvector-ready interface.
- Free-tier quotas shaped the design: model fallback chains, batched
  judging, caching, rate limiting, quota-paced benchmark chunks.
- Process-local cache/metrics/queue today; Redis (Upstash) code-ready
  behind env vars.

## What's next
Finish the benchmark, neural embeddings via pgvector, accounts, and
eval-gated CI (already live for the demo pipeline).

Live: https://quadagent.vercel.app · Benchmark: /benchmark · Metrics: /metrics
