"""Runtime configuration. Keys come from the environment only."""
import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")
    model: str = os.getenv("QUADAGENT_MODEL", "openai/gpt-oss-120b")
    # Planner/critic run on the smaller model: cheaper, faster, and a
    # different model than the writer reduces shared blind spots.
    fast_model: str = os.getenv("QUADAGENT_FAST_MODEL", "openai/gpt-oss-20b")

    # Multi-model critic panel: different model families vote on every
    # claim (batched per model). Majority wins; tie/unclear ->
    # NEEDS_MORE_EVIDENCE. A quota-exhausted judge is skipped.
    panel_enabled: bool = os.getenv("QUADAGENT_PANEL", "1") not in ("0", "false")
    panel_models: list[str] = [
        m.strip()
        for m in os.getenv(
            "QUADAGENT_PANEL_MODELS",
            "openai/gpt-oss-20b,openai/gpt-oss-120b,qwen/qwen3.8-27b",
        ).split(",")
        if m.strip()
    ]

    # Hard budgets per run — enforced in code, not prompts.
    max_sub_questions: int = int(os.getenv("QUADAGENT_MAX_SUB_QUESTIONS", "5"))
    max_sources_per_question: int = int(
        os.getenv("QUADAGENT_MAX_SOURCES_PER_QUESTION", "4")
    )
    max_claims: int = int(os.getenv("QUADAGENT_MAX_CLAIMS", "20"))
    max_revision_rounds: int = int(os.getenv("QUADAGENT_MAX_REVISION_ROUNDS", "2"))

    @property
    def live_ready(self) -> bool:
        return bool(self.groq_api_key and self.tavily_api_key)


settings = Settings()

class Budgets:
    """Per-run budgets. Deep mode ~2x standard (more quota per run)."""
    def __init__(self, deep: bool = False):
        self.deep = deep
        self.max_sub_questions = 8 if deep else settings.max_sub_questions
        self.max_sources_per_question = 6 if deep else settings.max_sources_per_question
        self.max_claims = 30 if deep else settings.max_claims
        self.max_revision_rounds = 3 if deep else settings.max_revision_rounds
