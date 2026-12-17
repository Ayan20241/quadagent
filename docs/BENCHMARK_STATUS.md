# Benchmark status (2026-12-17 ~11:02 IST)
- Progress: **13/50 questions** (partial, labelled everywhere).
- Numbers: baseline **39.3%** unsupported (35/89) vs QuadAgent **3.8%**
  (3/80; stored rate 0.037 after the harness's 3-decimal rounding).
- Taxonomy so far: baseline 14 citation failures; QuadAgent 0 citation
  failures, 28 claims caught by critic, 10 dropped.
- Ablations demo-verified: no-critic 33% (1/3) vs single-judge 0% (0/3)
  vs panel 0% (0/3) on the planted-overstatement demo question.
- **Quota state:** The 2026-12-17 chunk completed all 5 questions
  (9–13) with no Groq 429 — QuadAgent added 0 unsupported claims in
  this chunk (0/30), baseline 13/29. No model substitution was made:
  changing models mid-benchmark would break comparability. Remaining
  37 questions stay quota-paced, one chunk per run.
- Resume (after quota frees up):
  `QUADAGENT_MAX_SOURCES_PER_QUESTION=3 backend/.venv/bin/python eval/run_benchmark.py --chunk 5`
  then commit checkpoint + results + frontend/public/benchmark.json and
  update README numbers. Live ablation arms:
  `--ablation no-critic --chunk 5`, `--ablation panel --chunk 5`.
