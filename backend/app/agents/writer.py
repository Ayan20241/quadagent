"""Writer agent: sources -> claims, each forced to cite a source ID with a
verbatim quote. Citation validity is checked in code, not by an LLM:
the source must exist and the quote must appear in its text."""
import re

from app.config import settings
from app.llm import LLM, parse_json_list
from app.models import Claim, Source

SYSTEM = """You are the WRITER agent in a research system.
You are given numbered sources. Write 5-10 factual claims that together answer the question and its sub-questions.
Rules:
- Every claim must cite exactly one source_id from the list.
- Every claim must include a "quote": a short passage (max 25 words) copied
  word-for-word from that source. Copy it exactly; do not paraphrase the quote.
- Never invent facts or quotes. If the sources don't cover something, omit it.
Reply with ONLY a JSON array of objects:
[{"text": "...", "source_id": "S1", "quote": "..."}]"""


def _normalize(text: str) -> str:
    """Forgiving comparison: unicode-fold, unify quotes/dashes/percent
    spacing so a faithful quote is not rejected over typography."""
    import unicodedata

    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"\s+%", "%", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def write(llm: LLM, question: str, sources: list[Source], max_claims: int | None = None) -> list[Claim]:
    catalogue = "\n\n".join(
        f"[{s.id}] {s.title}\n{s.content[:700]}" for s in sources[:10]
    )
    raw = llm.complete(SYSTEM, f"Question: {question}\n\nSources:\n{catalogue}")
    claims: list[Claim] = []
    for item in parse_json_list(raw)[: max_claims or settings.max_claims]:
        if not isinstance(item, dict):
            continue
        claims.append(
            Claim(
                text=str(item.get("text", "")).strip(),
                source_id=str(item.get("source_id", "")).strip(),
                quote=str(item.get("quote", "")).strip(),
            )
        )
    return [c for c in claims if c.text]


def validate_citations(
    claims: list[Claim], sources: list[Source]
) -> tuple[list[Claim], list[Claim]]:
    """Split claims into (kept, dropped). A claim survives only if its
    source exists and its quote is verbatim in that source."""
    by_id = {s.id: s for s in sources}
    kept, dropped = [], []
    for claim in claims:
        source = by_id.get(claim.source_id)
        if source is None:
            claim.drop_reason = f"Cited source {claim.source_id!r} does not exist"
            dropped.append(claim)
        elif not claim.quote or _normalize(claim.quote) not in _normalize(
            source.content
        ):
            claim.drop_reason = "Quote not found verbatim in cited source"
            dropped.append(claim)
        else:
            claim.citation_valid = True
            kept.append(claim)
    return kept, dropped


REVISE_SYSTEM = """You are the WRITER agent revising claims the CRITIC rejected.
For each rejected claim you get the critic's reason. Rewrite the claim so it
says only what its quote actually supports, keeping the same source_id and
quote. If a claim cannot be fixed from its quote, omit it.
Reply with ONLY a JSON array of objects:
[{"text": "...", "source_id": "S1", "quote": "..."}]"""


def revise(
    llm: LLM, question: str, sources: list[Source], rejected: list[Claim]
) -> list[Claim]:
    """Rewrite rejected claims per critic feedback; citation validation
    runs again on the output, so a bad revision cannot slip through."""
    feedback = "\n\n".join(
        f"Rejected claim: {c.text}\nCited [{c.source_id}] quote: \"{c.quote}\"\n"
        f"Critic verdict: {c.verdict} — {c.verdict_reason}"
        for c in rejected
    )
    catalogue = "\n\n".join(
        f"[{s.id}] {s.title}\n{s.content[:700]}" for s in sources[:10]
    )
    raw = llm.complete(
        REVISE_SYSTEM,
        f"Question: {question}\n\nSources:\n{catalogue}\n\n{feedback}",
    )
    claims: list[Claim] = []
    for item in parse_json_list(raw)[: settings.max_claims]:
        if not isinstance(item, dict):
            continue
        claims.append(
            Claim(
                text=str(item.get("text", "")).strip(),
                source_id=str(item.get("source_id", "")).strip(),
                quote=str(item.get("quote", "")).strip(),
            )
        )
    return [c for c in claims if c.text]
