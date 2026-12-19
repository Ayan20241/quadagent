# Benchmark status (2026-12-19)
- Progress: **23/50 questions** (partial, labelled everywhere).
- Numbers: baseline **35.4%** unsupported (57/161) vs QuadAgent **7.9%**
  (10/127; stored rate 0.079 after the harness's 3-decimal rounding).
- Taxonomy so far: baseline 22 citation failures; QuadAgent 0 citation
  failures, 68 claims caught by critic, 25 dropped.
- Ablations demo-verified: no-critic 33% (1/3) vs single-judge 0% (0/3)
  vs panel 0% (0/3) on the planted-overstatement demo question.
- **Quota state:** The 2026-12-19 chunk completed all 5 questions
  (19–23) with no Groq 429 — QuadAgent added 4 unsupported claims in
  this chunk (4/26; 2 of them on the Mariana Trench question, 2/7),
  baseline 14/35. No model substitution was made:
  changing models mid-benchmark would break comparability. Remaining
  27 questions stay quota-paced, one chunk per run.
- **Env note:** the first 2026-12-18 attempt crashed at startup —
  httpx rejects the IPv6 entries in this VM's `NO_PROXY`. Sanitize it
  for the benchmark process only (below); no code change needed.
- Resume (after quota frees up):
  `NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 QUADAGENT_MAX_SOURCES_PER_QUESTION=3 backend/.venv/bin/python eval/run_benchmark.py --chunk 5`
  then commit checkpoint + results + frontend/public/benchmark.json and
  update README numbers. Live ablation arms:
  `--ablation no-critic --chunk 5`, `--ablation panel --chunk 5`.
