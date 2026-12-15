"""CI eval gate (demo mode, zero quota): pipeline must catch the planted
fabricated quote and publish only supported claims. Run: python eval/ci_eval.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.graph import run_research
from app.llm import FakeLLM
from app.search import FakeSearch

def main() -> int:
    r = run_research("What is the current market share of UPI in India?",
                     FakeLLM(), FakeSearch(), mode="demo")
    checks = {
        "published_claims>=2": len(r.claims) >= 2,
        "all_published_supported": all(c.verdict == "SUPPORTED" for c in r.claims),
        "fabricated_quote_dropped": len(r.dropped_claims) >= 1,
        "citations_valid": all(c.citation_valid for c in r.claims),
        "no_90pct_overstatement": all("90%" not in c.text for c in r.claims),
    }
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    return 0 if all(checks.values()) else 1

if __name__ == "__main__":
    raise SystemExit(main())
