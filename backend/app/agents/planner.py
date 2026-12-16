"""Planner agent: question -> independently searchable sub-questions."""
from app.config import settings
from app.llm import LLM, parse_json_list

SYSTEM = """You are the PLANNER agent in a research system.
Break the user's question into 3-5 sub-questions that can each be answered
by a web search. Reply with ONLY a JSON array of strings."""


def plan(llm: LLM, question: str, max_sub: int | None = None) -> list[str]:
    raw = llm.complete(SYSTEM, question)
    subs = [str(s).strip() for s in parse_json_list(raw) if str(s).strip()]
    if not subs:  # never let a bad LLM reply kill the run
        subs = [question]
    return subs[: max_sub or settings.max_sub_questions]
