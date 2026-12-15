"""LangGraph orchestration: planner -> retriever -> writer.

Phase 2 inserts the critic node after the writer with a revision loop.
State is a plain dict so every step is inspectable and loggable."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import planner, retriever, writer
from app.llm import LLM
from app.models import Claim, ResearchResult, Source
from app.search import SearchProvider


class RunState(TypedDict, total=False):
    question: str
    sub_questions: list[str]
    sources: list[Source]
    claims: list[Claim]
    dropped_claims: list[Claim]
    log: list[str]


def build_graph(llm: LLM, search: SearchProvider):
    def planner_node(state: RunState) -> RunState:
        subs = planner.plan(llm, state["question"])
        return {
            "sub_questions": subs,
            "log": state.get("log", [])
            + [f"Planner: broke question into {len(subs)} sub-questions"],
        }

    def retriever_node(state: RunState) -> RunState:
        sources = retriever.retrieve(search, state["sub_questions"])
        return {
            "sources": sources,
            "log": state.get("log", [])
            + [f"Retriever: collected {len(sources)} sources"],
        }

    def writer_node(state: RunState) -> RunState:
        draft = writer.write(llm, state["question"], state["sources"])
        kept, dropped = writer.validate_citations(draft, state["sources"])
        return {
            "claims": kept,
            "dropped_claims": dropped,
            "log": state.get("log", [])
            + [
                f"Writer: drafted {len(draft)} claims, "
                f"{len(kept)} passed citation validation, "
                f"{len(dropped)} dropped"
            ],
        }

    graph = StateGraph(RunState)
    graph.add_node("planner", planner_node)
    graph.add_node("retriever", retriever_node)
    graph.add_node("writer", writer_node)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "retriever")
    graph.add_edge("retriever", "writer")
    graph.add_edge("writer", END)
    return graph.compile()


def run_research(
    question: str, llm: LLM, search: SearchProvider, mode: str = "live"
) -> ResearchResult:
    final = build_graph(llm, search).invoke({"question": question, "log": []})
    return ResearchResult(
        question=question,
        sub_questions=final.get("sub_questions", []),
        sources=final.get("sources", []),
        claims=final.get("claims", []),
        dropped_claims=final.get("dropped_claims", []),
        log=final.get("log", []),
        mode=mode,
    )
