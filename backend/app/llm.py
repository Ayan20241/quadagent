"""LLM access. One interface, two implementations: GROQ (live) and a
deterministic fake (demo mode + tests) so the pipeline runs with zero keys."""
import json
from typing import Protocol


class LLM(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class GroqLLM:
    def __init__(self, api_key: str, model: str):
        from groq import Groq

        self._client = Groq(api_key=api_key)
        self._model = model

    def complete(self, system: str, user: str) -> str:
        import time

        from groq import RateLimitError

        for attempt, delay in enumerate([0, 3, 8, 20]):
            if delay:
                time.sleep(delay)
            try:
                resp = self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.2,
                )
                return resp.choices[0].message.content or ""
            except RateLimitError:
                if attempt == 3:
                    raise
        return ""


class FakeLLM:
    """Canned responses keyed by the agent marker in the system prompt.
    The demo script is deliberate:
    - writer emits one claim with a fabricated quote (citation check drops it)
    - writer overstates one claim beyond its quote (critic: UNSUPPORTED)
    - writer revises it to match the quote (critic: SUPPORTED)"""

    def complete(self, system: str, user: str) -> str:
        if "PLANNER" in system:
            return json.dumps(
                [
                    "How many UPI transactions were processed in the latest month?",
                    "In how many countries is UPI accepted?",
                    "What share of digital payments in India does UPI hold?",
                ]
            )
        if "revising claims" in system:
            return json.dumps(
                [
                    {
                        "text": "UPI accounts for the majority of digital "
                        "payment volume in India.",
                        "source_id": "S1",
                        "quote": "UPI accounts for the majority of digital "
                        "payment volume in India",
                    }
                ]
            )
        if "WRITER" in system:
            return json.dumps(
                [
                    {
                        "text": "UPI processed 16.7 billion transactions in October 2026.",
                        "source_id": "S1",
                        "quote": "UPI processed 16.7 billion transactions in October 2026",
                    },
                    {
                        "text": "UPI is accepted in 7 countries outside India.",
                        "source_id": "S2",
                        "quote": "UPI acceptance has expanded to seven countries",
                    },
                    {
                        "text": "UPI accounts for 90% of all digital payments in India.",
                        "source_id": "S1",
                        "quote": "UPI accounts for the majority of digital "
                        "payment volume in India",
                    },
                    {
                        "text": "Cash usage in India has fallen to zero.",
                        "source_id": "S1",
                        "quote": "cash usage has fallen to zero across India",
                    },
                ]
            )
        if "counter-evidence" in system:
            return json.dumps(
                {"contradicted": False, "reason": "No contradicting source found"}
            )
        if "numbered claims" in system:
            import re

            parts = re.split(r"\n\n(?=\d+\. Claim:)", user)
            return json.dumps(
                [
                    {
                        "verdict": "UNSUPPORTED",
                        "reason": "Quote says 'majority', claim invents a "
                        "precise 90% figure",
                    }
                    if "90%" in part
                    else {
                        "verdict": "SUPPORTED",
                        "reason": "Quote directly states the claim",
                    }
                    for part in parts
                ]
            )
        if "CRITIC" in system:
            if "90%" in user:
                return json.dumps(
                    {
                        "verdict": "UNSUPPORTED",
                        "reason": "Quote says 'majority', claim invents a "
                        "precise 90% figure",
                    }
                )
            return json.dumps(
                {"verdict": "SUPPORTED", "reason": "Quote directly states the claim"}
            )
        return "{}"


def parse_json_list(raw: str) -> list:
    """LLMs wrap JSON in prose/fences; extract the first [...] block."""
    start, end = raw.find("["), raw.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return []
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []
