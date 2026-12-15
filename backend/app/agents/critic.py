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


BATCH_SYSTEM = """You are the CRITIC agent in a research system. Your job is to
try to DISPROVE claims, not to agree with them.
You are given numbered claims, each with the exact quote cited for it.
Judge each strictly: does the quote, on its own, fully support the claim?
- Claim says more than the quote (bigger numbers, stronger wording,
  wider scope) -> UNSUPPORTED
- Quote is about a different fact -> UNSUPPORTED
- Quote too vague to decide -> NEEDS_MORE_EVIDENCE
- Quote directly establishes the claim -> SUPPORTED
Reply with ONLY a JSON array, one object per claim, same order:
[{"verdict": "...", "reason": "one sentence"}]"""


def judge_batch(llm: LLM, claims: list[Claim]) -> list[tuple[str, str]]:
    """One judge call for all claims — free-tier request limits make
    per-claim judging wasteful. Falls back to per-claim on bad output."""
    from app.llm import parse_json_list

    listing = "\n\n".join(
        f"{i + 1}. Claim: {c.text}\n   Cited quote: \"{c.quote}\""
        for i, c in enumerate(claims)
    )
    raw = llm.complete(BATCH_SYSTEM, listing)
    items = parse_json_list(raw)
    if len(items) != len(claims) or not all(
        isinstance(it, dict) for it in items
    ):
        return [judge_entailment(llm, c) for c in claims]
    verdicts = []
    for item in items:
        verdict = str(item.get("verdict", "")).upper()
        if verdict not in (SUPPORTED, UNSUPPORTED, NEEDS_MORE_EVIDENCE):
            verdict = NEEDS_MORE_EVIDENCE
        verdicts.append((verdict, str(item.get("reason", "")).strip()))
    return verdicts


def _aggregate(votes: list[str]) -> str:
    """Majority verdict; tie or no clear majority -> NEEDS_MORE_EVIDENCE
    (an undecided panel has not verified anything)."""
    if not votes:
        return NEEDS_MORE_EVIDENCE
    counts = {v: votes.count(v) for v in set(votes)}
    top = max(counts.values())
    winners = [v for v, n in counts.items() if n == top]
    if len(winners) != 1 or top * 2 <= len(votes):
        return NEEDS_MORE_EVIDENCE
    return winners[0]


def review(
    llm,
    search: SearchProvider,
    claims: list[Claim],
    sources: list[Source],
) -> list[Claim]:
    """Apply verdicts in place and return the claims.

    `llm` may be one judge or a panel (list) of judges from different
    model families. Each judge votes batched (one call per judge);
    majority wins. A judge that errors (quota exhausted on every
    fallback) is skipped — the panel degrades, it does not fail."""
    if not claims:
        return claims
    judges = llm if isinstance(llm, list) else [llm]
    per_judge: list[tuple[str, list[tuple[str, str]]]] = []
    last_error: Exception | None = None
    for judge in judges:
        try:
            verdicts = judge_batch(judge, claims)
        except Exception as exc:  # quota-exhausted judge: skip, keep panel
            last_error = exc
            continue
        per_judge.append((getattr(judge, "model_name", "judge"), verdicts))
    if not per_judge:
        raise last_error  # type: ignore[misc]

    for i, claim in enumerate(claims):
        votes = [
            {"model": name, "verdict": verdicts[i][0], "reason": verdicts[i][1]}
            for name, verdicts in per_judge
        ]
        claim.panel_votes = votes
        verdict = _aggregate([v["verdict"] for v in votes])
        # Reason: first judge that voted the winning way.
        reason = next(
            (v["reason"] for v in votes if v["verdict"] == verdict),
            votes[0]["reason"],
        )
        if verdict == NEEDS_MORE_EVIDENCE and len(votes) > 1:
            tally = ", ".join(f"{v['model'].split('/')[-1]}: {v['verdict']}" for v in votes)
            reason = f"Critic panel split ({tally})"
        import os

        if verdict == SUPPORTED and os.getenv("QUADAGENT_COUNTER_EVIDENCE", "1") != "0":
            contradicted, counter_reason = check_counter_evidence(
                judges[0], search, claim
            )
            if contradicted:
                verdict, reason = CONTRADICTED, counter_reason
        claim.verdict = verdict
        claim.verdict_reason = reason
    return claims
