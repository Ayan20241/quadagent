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
