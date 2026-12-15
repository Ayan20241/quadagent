"""Single-claim verification: check one statement against web sources
through the same critic used for full reports."""
from app.agents import critic, retriever
from app.models import Claim


def verify_claim(llm, search, panel, statement: str) -> dict:
    sources = retriever.retrieve(search, [statement])
    if not sources:
        return {
            "statement": statement,
            "verdict": "NEEDS_MORE_EVIDENCE",
            "reason": "No sources found to check against.",
            "sources": [],
        }
    # Quote = best-matching source excerpt; the critic judges entailment
    # of the statement against that excerpt, then counter-evidence runs.
    best = max(
        sources,
        key=lambda s: len(
            set(statement.lower().split()) & set(s.content.lower().split())
        ),
    )
    claim = Claim(
        text=statement,
        source_id=best.id,
        quote=best.content[:400],
        citation_valid=True,
    )
    reviewed = critic.review(panel or llm, search, [claim], sources)
    c = reviewed[0]
    return {
        "statement": statement,
        "verdict": c.verdict,
        "reason": c.verdict_reason,
        "panel_votes": c.panel_votes,
        "sources": [
            {"id": s.id, "title": s.title, "url": s.url,
             "quality_score": s.quality_score, "quality_label": s.quality_label}
            for s in sources
        ],
    }
