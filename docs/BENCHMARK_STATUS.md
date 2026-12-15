# Benchmark status (2026-12-16 ~02:55 IST)
- Progress: **5/50 questions** (partial, labelled everywhere).
- Numbers: baseline **40.5%** unsupported (17/42) vs QuadAgent **6.2%** (2/32).
- Taxonomy so far: baseline 7 citation failures; QuadAgent 0 citation
  failures, 8 claims caught by critic, 4 dropped+disclosed.
- Ablations demo-verified: no-critic 33% (1/3) vs single-judge 0% (0/3)
  vs panel 0% (0/3) on the planted-overstatement demo question.
- **Quota state:** Groq daily caps exhausted on all three pipeline models
  (gpt-oss-120b, gpt-oss-20b, qwen3.8-27b — RPD 100/100 on qwen; two
  chunk attempts tonight stopped at question 6 with 429). The only other
  text model on the account (allam-2-7b) was deliberately NOT substituted:
  changing models mid-benchmark would break comparability.
- Resume (after daily reset): 
  `QUADAGENT_MAX_SOURCES_PER_QUESTION=3 backend/.venv/bin/python eval/run_benchmark.py --chunk 5`
  then commit checkpoint + results + frontend/public/benchmark.json and
  update README numbers. Live ablation arms:
  `--ablation no-critic --chunk 5`, `--ablation panel --chunk 5`.
