"""Follow-up questions over a finished report.

Answers may ONLY use the report's verified claims and sources, citing
claim numbers / source IDs. If the report doesn't cover the question,
the answer must say so — no new unverified facts sneak in through chat.
"""
import json

from app.llm import LLM
from app.models import Claim, Source

SYSTEM = """You are QuadAgent answering a FOLLOW-UP question about a finished
verified research report. Rules:
- Answer ONLY from the verified claims and sources below. Never add facts
  from your own knowledge.
- Cite the claim numbers you used like [C1] and source IDs like [S2].
- If the report does not cover the question, set "covered" to false and
  briefly say what is missing. Do not guess.
Reply with ONLY a JSON object:
{"covered": true/false, "answer": "...", "cited_claims": [1, 2]}"""


def answer_followup(
    llm: LLM, question: str, claims: list[Claim], sources: list[Source]
) -> dict:
    claim_lines = "\n".join(
        f"[C{i + 1}] {c.text} (source [{c.source_id}], quote: \"{c.quote}\")"
        for i, c in enumerate(claims)
    )
    source_lines = "\n".join(f"[{s.id}] {s.title} — {s.url}" for s in sources)
    raw = llm.complete(
        SYSTEM,
        f"Verified claims:\n{claim_lines}\n\nSources:\n{source_lines}\n\n"
        f"Follow-up question: {question}",
    )
    start, end = raw.find("{"), raw.rfind("}")
    data: dict = {}
    if start != -1 and end > start:
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            data = {}
    if not data.get("answer"):
        return {
            "covered": False,
            "answer": "The report doesn't cover that. Run a fresh research "
            "question to verify it properly.",
            "cited_claims": [],
        }
    cited = [
        int(n)
        for n in data.get("cited_claims", [])
        if isinstance(n, (int, float)) and 1 <= int(n) <= len(claims)
    ]
    return {
        "covered": bool(data.get("covered")),
        "answer": str(data["answer"]).strip(),
        "cited_claims": cited,
    }
