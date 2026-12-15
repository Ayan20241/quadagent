"""QuadAgent evaluation harness (Phase 4).

Compares, on the same questions and the same retrieved sources:
  A) Baseline — single model writes cited claims once, no verification
     (the Perplexity-style pattern: citation without verification).
  B) QuadAgent — full planner/retriever/writer/critic pipeline.

Headline metric: unsupported-claim rate in the PUBLISHED answer, judged by
the critic's entailment check + verbatim citation validation.

Usage (resumable — checkpoint after every question):
  python eval/run_benchmark.py --chunk 5     # next 5 unfinished questions
  python eval/run_benchmark.py --demo        # offline smoke test
  python eval/run_benchmark.py --reset       # discard checkpoint
  python eval/run_benchmark.py --ablation panel        # 3-model critic panel
  python eval/run_benchmark.py --ablation single-judge # one critic model (default, matches first 3 rows)
  python eval/run_benchmark.py --ablation no-critic    # citation check only, no critic
Ablations checkpoint to eval/checkpoint-<ablation>.json so arms never mix.

Quota pacing: ~15-25 Tavily searches + ~10 LLM calls per question with
QUADAGENT_MAX_SOURCES_PER_QUESTION=3 and counter-evidence judging only.
50 questions ≈ 750-1,250 searches — spread over days/months on free tier.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.agents import critic, planner, retriever, writer  # noqa: E402
from app.config import settings  # noqa: E402
from app.graph import run_research  # noqa: E402
from app.llm import FakeLLM, GroqLLM  # noqa: E402
from app.search import FakeSearch, TavilySearch  # noqa: E402
from app.semantic import rank_sources  # noqa: E402


def measure_claims(llm, search, claims, sources) -> dict:
    """Judge a set of published claims the same way for both systems."""
    kept, dropped = writer.validate_citations(claims, sources)
    reviewed = critic.review(llm, search, kept, sources)
    supported = sum(1 for c in reviewed if c.verdict == "SUPPORTED")
    total = len(claims)
    unsupported = total - supported
    return {
        "claims": total,
        "supported": supported,
        "unsupported": unsupported,
        "unsupported_rate": round(unsupported / total, 3) if total else None,
        "citation_failures": len(dropped),
    }


def run_one(question: str, llm, fast, search, ablation: str = "single-judge", panel=None) -> dict:
    # Shared retrieval so both systems see identical sources.
    subs = planner.plan(fast, question)
    sources = rank_sources(retriever.retrieve(search, subs), [question] + subs)
    for i, src in enumerate(sources):
        src.id = f"S{i + 1}"

    # A) Baseline: write once, publish everything.
    t0 = time.time()
    baseline_claims = writer.write(llm, question, sources)
    baseline = measure_claims(fast, search, baseline_claims, sources)
    baseline["seconds"] = round(time.time() - t0, 1)

    # B) QuadAgent arm, per ablation:
    #   no-critic    -> writer + citation validation only (critic removed)
    #   single-judge -> full pipeline, one critic model
    #   panel        -> full pipeline, 3-model critic panel (production)
    t0 = time.time()
    if ablation == "no-critic":
        drafted = writer.write(llm, question, sources)
        kept, dropped_nc = writer.validate_citations(drafted, sources)
        quad = measure_claims(fast, search, kept, sources)
        quad["seconds"] = round(time.time() - t0, 1)
        quad["drafted"] = len(drafted)
        quad["caught_by_critic"] = 0
        quad["dropped"] = len(dropped_nc)
        return {"question": question, "baseline": baseline, "quadagent": quad,
                "ablation": ablation}
    result = run_research(question, llm, search, mode="live", fast_llm=fast,
                          panel_llms=panel if ablation == "panel" else None)
    quad = measure_claims(fast, search, result.claims, result.sources)
    quad["seconds"] = round(time.time() - t0, 1)
    quad["drafted"] = result.verification.claims_checked
    quad["caught_by_critic"] = (
        result.verification.unsupported + result.verification.contradicted
    )
    quad["dropped"] = result.verification.dropped

    return {"question": question, "baseline": baseline, "quadagent": quad,
            "ablation": ablation}


def aggregate(rows: list[dict], key: str) -> dict:
    claims = sum(r[key]["claims"] for r in rows)
    unsupported = sum(r[key]["unsupported"] for r in rows)
    return {
        "questions": len(rows),
        "claims": claims,
        "unsupported": unsupported,
        "unsupported_rate": round(unsupported / claims, 3) if claims else None,
        "avg_seconds": round(sum(r[key]["seconds"] for r in rows) / len(rows), 1)
        if rows
        else None,
    }



def load_checkpoint(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0,
                        help="only consider the first N questions")
    parser.add_argument("--chunk", type=int, default=5,
                        help="max NEW questions this run (quota pacing)")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--reset", action="store_true",
                        help="discard checkpoint and start over")
    parser.add_argument("--ablation", default="single-judge",
                        choices=["no-critic", "single-judge", "panel"],
                        help="QuadAgent-arm configuration under test")
    args = parser.parse_args()

    questions = json.loads((Path(__file__).parent / "questions.json").read_text())
    total = len(questions)
    if args.limit:
        questions = questions[: args.limit]

    if args.demo or not settings.live_ready:
        llm = fast = FakeLLM()
        search = FakeSearch()
        mode = "demo"
    else:
        llm = GroqLLM(settings.groq_api_key, settings.model)
        fast = GroqLLM(settings.groq_api_key, settings.fast_model)
        search = TavilySearch(settings.tavily_api_key)
        mode = "live"
    panel = None
    if args.ablation == "panel" and mode == "live":
        panel = [GroqLLM(settings.groq_api_key, m)
                 for m in settings.panel_models]

    checkpoint_name = ("checkpoint.json" if args.ablation == "single-judge"
                       else f"checkpoint-{args.ablation}.json")
    checkpoint_path = Path(__file__).parent / checkpoint_name
    checkpoint = {} if args.reset or mode == "demo" else load_checkpoint(checkpoint_path)
    done = checkpoint.get("rows", {})
    todo = [q for q in questions if q not in done][: args.chunk]
    print(f"{len(done)}/{total} already done; running {len(todo)} new "
          f"({mode} mode)", flush=True)

    for question in todo:
        print(f"[{len(done) + 1}/{total}] {question}", flush=True)
        try:
            row = run_one(question, llm, fast, search, args.ablation, panel)
        except Exception as exc:
            print(f"    stopped (quota?): {exc}", flush=True)
            break
        done[question] = row
        # Checkpoint after EVERY question — a quota wall loses nothing.
        if mode == "live":
            checkpoint_path.write_text(json.dumps({"rows": done}, indent=2))
        print(
            f"    baseline unsupported {row['baseline']['unsupported']}/"
            f"{row['baseline']['claims']} · quadagent unsupported "
            f"{row['quadagent']['unsupported']}/{row['quadagent']['claims']}",
            flush=True,
        )

    rows = [done[q] for q in questions if q in done]
    summary = {
        "mode": mode,
        "total_questions": total,
        "completed_questions": len(rows),
        "partial": len(rows) < total,
        "ablation": args.ablation,
        "baseline": aggregate(rows, "baseline"),
        "quadagent": aggregate(rows, "quadagent"),
        "rows": rows,
    }
    out = Path(__file__).parent / "results.json"
    out.write_text(json.dumps(summary, indent=2))
    # Public copy the frontend benchmark page renders.
    public = Path(__file__).parent.parent / "frontend" / "public" / "benchmark.json"
    if args.ablation == "single-judge" and mode == "live":
        public.parent.mkdir(parents=True, exist_ok=True)
        public.write_text(json.dumps(summary, indent=2))
    print("\n=== Summary ===")
    print(json.dumps({k: summary[k] for k in
                      ("mode", "completed_questions", "total_questions",
                       "partial", "baseline", "quadagent")}, indent=2))
    print(f"Results: {out}\nPublic copy: {public}")
    if summary["partial"] and mode == "live":
        print("Resume anytime: python eval/run_benchmark.py --chunk 5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
