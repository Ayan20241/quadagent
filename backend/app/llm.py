"""LLM access. One interface, two implementations: GROQ (live) and a
deterministic fake (demo mode + tests) so the pipeline runs with zero keys."""
import json
from typing import Protocol


class LLM(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class GroqLLM:
    """GROQ with a model fallback chain. Free tier caps each model
    separately (e.g. 100 requests/day), so a daily-cap 429 on one model
    falls through to the next instead of failing the whole run.
    Per-minute (TPM) limits retry with backoff on the same model."""

    FALLBACKS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]

    def __init__(self, api_key: str, model: str):
        from groq import Groq

        self._client = Groq(api_key=api_key)
        self.model_name = model
        self.calls = 0
        self.models_used: list[str] = []
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self._models = [model] + [m for m in self.FALLBACKS if m != model]

    def complete(self, system: str, user: str) -> str:
        import time

        from groq import RateLimitError

        last_error: Exception | None = None
        for model in self._models:
            for attempt, delay in enumerate([0, 3, 8]):
                if delay:
                    time.sleep(delay)
                try:
                    resp = self._client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        temperature=0.2,
                    )
                    self.calls += 1
                    usage = getattr(resp, "usage", None)
                    if usage:
                        self.prompt_tokens += getattr(usage, "prompt_tokens", 0) or 0
                        self.completion_tokens += getattr(usage, "completion_tokens", 0) or 0
                    if model not in self.models_used:
                        self.models_used.append(model)
                    return resp.choices[0].message.content or ""
                except RateLimitError as exc:
                    last_error = exc
                    if "per day" in str(exc) or "RPD" in str(exc):
                        break  # daily cap: next model, no point waiting
                    if attempt == 2:
                        break
        raise last_error  # type: ignore[misc]


class FakeLLM:
    """Canned responses keyed by the agent marker in the system prompt.
    The demo script is deliberate:
    - writer emits one claim with a fabricated quote (citation check drops it)
    - writer overstates one claim beyond its quote (critic: UNSUPPORTED)
    - writer revises it to match the quote (critic: SUPPORTED)"""

    model_name = "demo-fake"
    calls = 0
    models_used: list[str] = ["demo-fake"]


    @staticmethod
    def _resolve_source(user: str, quote: str, fallback: str = "S1") -> str:
        """Demo claims must cite whichever ID semantic ranking assigned:
        find the catalogue block [S#] whose text contains the quote."""
        import re as _re
        blocks = _re.split(r"\[(S\d+)\]", user)
        # blocks: [pre, id, body, id, body, ...]
        for i in range(1, len(blocks) - 1, 2):
            if quote.lower() in blocks[i + 1].lower():
                return blocks[i]
        return fallback

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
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
                        "source_id": self._resolve_source(user, "UPI accounts for the majority"),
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
                        "source_id": self._resolve_source(user, "UPI processed 16.7 billion"),
                        "quote": "UPI processed 16.7 billion transactions in October 2026",
                    },
                    {
                        "text": "UPI is accepted in 7 countries outside India.",
                        "source_id": self._resolve_source(user, "UPI acceptance has expanded", "S2"),
                        "quote": "UPI acceptance has expanded to seven countries",
                    },
                    {
                        "text": "UPI accounts for 90% of all digital payments in India.",
                        "source_id": self._resolve_source(user, "UPI accounts for the majority"),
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
        if "TRANSLATOR" in system:
            import re

            lines = [re.sub(r"^\d+\.\s*", "", ln) for ln in user.splitlines() if ln.strip()]
            demo_hi = {
                "16.7 billion": "UPI ने अक्टूबर 2026 में 16.7 अरब लेनदेन संसाधित किए।",
                "7 countries": "UPI भारत के बाहर 7 देशों में स्वीकार किया जाता है।",
                "majority": "UPI भारत में डिजिटल भुगतान मात्रा का अधिकांश हिस्सा है।",
            }
            out = []
            for ln in lines:
                out.append(next((v for k, v in demo_hi.items() if k in ln),
                                "हिंदी अनुवाद (डेमो): " + ln))
            return json.dumps(out, ensure_ascii=False)
        if "FOLLOW-UP" in system:
            # Demo follow-up: answer from claim 1 if the question mentions
            # transactions/UPI volume, else honestly not covered.
            q = user.rsplit("Follow-up question:", 1)[-1].lower()
            if any(w in q for w in ("transaction", "volume", "how many", "share", "majority")):
                return json.dumps({
                    "covered": True,
                    "answer": "From the verified report: UPI processed 16.7 "
                    "billion transactions in October 2026 [C1], and it "
                    "accounts for the majority of digital payment volume "
                    "in India [C3].",
                    "cited_claims": [1, 3],
                })
            return json.dumps({
                "covered": False,
                "answer": "The verified report doesn't cover that — it only "
                "establishes transaction volume, country acceptance, and "
                "payment share. Run a fresh research question for this.",
                "cited_claims": [],
            })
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
