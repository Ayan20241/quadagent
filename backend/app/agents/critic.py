"""Critic agent: adversarial verification of every claim.

Three checks per claim:
1. Entailment — does the quoted passage actually support the claim as
   written? (LLM judge, strict prompt.) Citation is not verification:
   a real quote can still fail to support an overstated claim.
2. Counter-evidence — search for sources that contradict the claim and
   ask the judge whether any of them actually do.
3. Citation validity — already enforced in code by the writer module
   (source exists, quote verbatim) before claims reach the critic.

Verdicts: SUPPORTED / UNSUPPORTED / CONTRADICTED / NEEDS_MORE_EVIDENCE.
Anything not SUPPORTED goes back for revision; after the round cap it is
dropped and disclosed."""
import json

from app.llm import LLM
from app.models import (
    CONTRADICTED,
    NEEDS_MORE_EVIDENCE,
    SUPPORTED,
    UNSUPPORTED,
    Claim,
    Source,
)
from app.search import SearchProvider

ENTAILMENT_SYSTEM = """You are the CRITIC agent in a research system. Your job is to
try to DISPROVE claims, not to agree with them.
You are given a claim and the exact quote cited for it.
Judge strictly: does the quote, on its own, fully support the claim as written?
- If the claim says more than the quote (bigger numbers, stronger wording,
  wider scope), it is UNSUPPORTED.
- If the quote is about a different fact, it is UNSUPPORTED.
- If the quote is too vague to decide, it is NEEDS_MORE_EVIDENCE.
- Only if the quote directly establishes the claim, it is SUPPORTED.
Reply with ONLY a JSON object: {"verdict": "...", "reason": "one sentence"}"""

COUNTER_SYSTEM = """You are the CRITIC agent checking for counter-evidence.
You are given a claim and search results. Does any result directly
contradict the claim (different number, opposite fact)?
Reply with ONLY a JSON object:
{"contradicted": true/false, "reason": "one sentence"}"""


def _parse_object(raw: str) -> dict:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return {}
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def judge_entailment(llm: LLM, claim: Claim) -> tuple[str, str]:
    raw = llm.complete(
        ENTAILMENT_SYSTEM,
        f"Claim: {claim.text}\nCited quote: \"{claim.quote}\"",
    )
    data = _parse_object(raw)
    verdict = str(data.get("verdict", "")).upper()
    if verdict not in (SUPPORTED, UNSUPPORTED, NEEDS_MORE_EVIDENCE):
        # A judge that can't answer clearly has not verified anything.
        return NEEDS_MORE_EVIDENCE, "Critic returned no clear verdict"
    return verdict, str(data.get("reason", "")).strip()


def check_counter_evidence(
    llm: LLM, search: SearchProvider, claim: Claim
) -> tuple[bool, str]:
    hits = search.search(claim.text, max_results=3)
    if not hits:
        return False, ""
    catalogue = "\n\n".join(f"{h['title']}\n{h['content']}" for h in hits)
    raw = llm.complete(
        COUNTER_SYSTEM, f"Claim: {claim.text}\n\nSearch results:\n{catalogue}"
    )
    data = _parse_object(raw)
    return bool(data.get("contradicted")), str(data.get("reason", "")).strip()


def review(
    llm: LLM, search: SearchProvider, claims: list[Claim], sources: list[Source]
) -> list[Claim]:
    """Apply verdicts in place and return the claims."""
    for claim in claims:
        verdict, reason = judge_entailment(llm, claim)
        if verdict == SUPPORTED:
            contradicted, counter_reason = check_counter_evidence(
                llm, search, claim
            )
            if contradicted:
                verdict, reason = CONTRADICTED, counter_reason
        claim.verdict = verdict
        claim.verdict_reason = reason
    return claims
