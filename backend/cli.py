"""CLI runner: python cli.py "your question" [--demo]"""
import argparse
import sys

from app.config import settings
from app.graph import run_research
from app.llm import FakeLLM, GroqLLM
from app.search import FakeSearch, TavilySearch


def main() -> int:
    parser = argparse.ArgumentParser(description="QuadAgent research run")
    parser.add_argument("question")
    parser.add_argument(
        "--demo", action="store_true", help="fake LLM/search, no keys needed"
    )
    args = parser.parse_args()

    if args.demo or not settings.live_ready:
        if not args.demo:
            print("No API keys found — running in demo mode.\n", file=sys.stderr)
        result = run_research(args.question, FakeLLM(), FakeSearch(), mode="demo")
    else:
        result = run_research(
            args.question,
            GroqLLM(settings.groq_api_key, settings.model),
            TavilySearch(settings.tavily_api_key),
            mode="live",
            fast_llm=GroqLLM(settings.groq_api_key, settings.fast_model),
        )

    for line in result.log:
        print(f"  {line}")
    v = result.verification
    print(
        f"\nVerification: {v.claims_checked} claims checked · "
        f"{v.supported} supported · {v.unsupported} unsupported · "
        f"{v.contradicted} contradicted · "
        f"{v.needs_more_evidence} needed more evidence · "
        f"{v.dropped} dropped · {v.revision_rounds} revision round(s)"
    )
    print(f"\nVerified report ({result.mode} mode) — {result.question}\n")
    for claim in result.claims:
        print(f"- {claim.text} [{claim.source_id}]")
    if result.dropped_claims:
        print("\nDropped (disclosed):")
        for claim in result.dropped_claims:
            print(f"- {claim.text}  ({claim.drop_reason})")
    print("\nSources:")
    for source in result.sources:
        print(f"[{source.id}] {source.title} — {source.url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
