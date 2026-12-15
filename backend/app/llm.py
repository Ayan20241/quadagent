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
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
        )
        return resp.choices[0].message.content or ""


class FakeLLM:
    """Canned responses keyed by the agent marker in the system prompt.
    The writer deliberately emits one claim with a fabricated quote so
    citation validation has something real to catch in demo mode."""

    def complete(self, system: str, user: str) -> str:
        if "PLANNER" in system:
            return json.dumps(
                [
                    "How many UPI transactions were processed in the latest month?",
                    "In how many countries is UPI accepted?",
                    "What share of digital payments in India does UPI hold?",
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
                        "text": "Cash usage in India has fallen to zero.",
                        "source_id": "S1",
                        "quote": "cash usage has fallen to zero across India",
                    },
                ]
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
