# Benchmark status (2026-12-16 ~10:24 IST)
- Progress: **8/50 questions** (partial, labelled everywhere).
- Numbers: baseline **36.7%** unsupported (22/60) vs QuadAgent **6.0%** (3/50).
- Taxonomy so far: baseline 8 citation failures; QuadAgent 0 citation
  failures, 12 claims caught by critic, 7 dropped+disclosed.
- Ablations demo-verified: no-critic 33% (1/3) vs single-judge 0% (0/3)
  vs panel 0% (0/3) on the planted-overstatement demo question.
- **Quota state:** The 2026-12-16 10:14 IST resume chunk completed
  questions 6–8, then stopped at question 9 with Groq 429: qwen/qwen3.8-27b
  requests-per-day cap reached (100/100, retry suggested in ~14m at that
  point — rolling window, so a later chunk may get further). No model
  substitution was made: changing models mid-benchmark would break
  comparability. Remaining 42 questions stay quota-paced.
- Resume (after quota frees up): 
  `QUADAGENT_MAX_SOURCES_PER_QUESTION=3 backend/.venv/bin/python eval/run_benchmark.py --chunk 5`
  then commit checkpoint + results + frontend/public/benchmark.json and
  update README numbers. Live ablation arms:
  `--ablation no-critic --chunk 5`, `--ablation panel --chunk 5`.
