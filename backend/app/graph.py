"""LangGraph orchestration:
planner -> retriever -> writer -> critic -> (revise loop) -> report.

The critic reviews every claim. Rejected claims go back to the writer with
the critic's reasons, up to settings.max_revision_rounds times. Claims that
never pass are dropped and disclosed. Only SUPPORTED claims reach the
report."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import critic, planner, retriever, writer
from app.config import settings
from app.llm import LLM
from app.models import (
    CONTRADICTED,
    NEEDS_MORE_EVIDENCE,
    SUPPORTED,
    UNSUPPORTED,
    Claim,
    ResearchResult,
    Source,
    VerificationStats,
)
from app.search import SearchProvider


class RunState(TypedDict, total=False):
    question: str
    sub_questions: list[str]
    sources: list[Source]
    pending: list[Claim]  # written, awaiting critic
    claims: list[Claim]  # SUPPORTED, final
    dropped_claims: list[Claim]
    round: int
    stats: VerificationStats
    log: list[str]


def build_graph(llm: LLM, search: SearchProvider, fast_llm: LLM | None = None, panel_llms: list | None = None):
    fast = fast_llm or llm
    def planner_node(state: RunState) -> RunState:
        subs = planner.plan(fast, state["question"])
        return {
            "sub_questions": subs,
            "round": 0,
            "stats": VerificationStats(),
            "claims": [],
            "dropped_claims": [],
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
            "pending": kept,
            "dropped_claims": state.get("dropped_claims", []) + dropped,
            "log": state.get("log", [])
            + [
                f"Writer: drafted {len(draft)} claims, "
                f"{len(kept)} passed citation validation, "
                f"{len(dropped)} dropped"
            ],
        }

    def critic_node(state: RunState) -> RunState:
        stats = state["stats"]
        reviewed = critic.review(panel_llms or fast, search, state["pending"], state["sources"])
        stats.claims_checked += len(reviewed)
        supported = [c for c in reviewed if c.verdict == SUPPORTED]
        rejected = [c for c in reviewed if c.verdict != SUPPORTED]
        stats.supported += len(supported)
        stats.unsupported += sum(1 for c in rejected if c.verdict == UNSUPPORTED)
        stats.contradicted += sum(1 for c in rejected if c.verdict == CONTRADICTED)
        stats.needs_more_evidence += sum(
            1 for c in rejected if c.verdict == NEEDS_MORE_EVIDENCE
        )
        log = state.get("log", []) + [
            f"Critic (round {state['round']}): {len(supported)} supported, "
            f"{len(rejected)} rejected"
        ]
        for claim in rejected:
            log.append(
                f"  ✗ {claim.verdict}: \"{claim.text}\" — {claim.verdict_reason}"
            )
        return {
            "claims": state.get("claims", []) + supported,
            "pending": rejected,
            "stats": stats,
            "log": log,
        }

    def revise_node(state: RunState) -> RunState:
        rejected = state["pending"]
        # NEEDS_MORE_EVIDENCE claims get one more retrieval pass first.
        needy = [c for c in rejected if c.verdict == NEEDS_MORE_EVIDENCE]
        sources = state["sources"]
        if needy:
            extra = retriever.retrieve(search, [c.text for c in needy])
            known = {s.url for s in sources}
            fresh = [s for s in extra if s.url not in known]
            for i, source in enumerate(fresh):
                source.id = f"S{len(sources) + i + 1}"
            sources = sources + fresh
        revised = writer.revise(llm, state["question"], sources, rejected)
        for claim in revised:
            claim.round = state["round"] + 1
        kept, dropped = writer.validate_citations(revised, sources)
        stats = state["stats"]
        stats.revision_rounds += 1
        return {
            "sources": sources,
            "pending": kept,
            "dropped_claims": state.get("dropped_claims", []) + dropped,
            "round": state["round"] + 1,
            "stats": stats,
            "log": state.get("log", [])
            + [
                f"Writer revision {state['round'] + 1}: "
                f"{len(rejected)} rejected -> {len(kept)} rewritten, "
                f"{len(dropped)} dropped on citation check"
            ],
        }

    def finalize_node(state: RunState) -> RunState:
        # Anything still pending never passed the critic: drop + disclose.
        leftover = state.get("pending", [])
        for claim in leftover:
            claim.drop_reason = (
                f"Did not pass critic after {settings.max_revision_rounds} "
                f"revision rounds ({claim.verdict}: {claim.verdict_reason})"
            )
        stats = state["stats"]
        stats.dropped = len(state.get("dropped_claims", [])) + len(leftover)
        return {
            "pending": [],
            "dropped_claims": state.get("dropped_claims", []) + leftover,
            "stats": stats,
            "log": state.get("log", [])
            + [
                f"Final: {len(state.get('claims', []))} verified claims, "
                f"{stats.dropped} dropped"
            ],
        }

    def after_critic(state: RunState) -> str:
        if state["pending"] and state["round"] < settings.max_revision_rounds:
            return "revise"
        return "finalize"

    graph = StateGraph(RunState)
    graph.add_node("planner", planner_node)
    graph.add_node("retriever", retriever_node)
    graph.add_node("writer", writer_node)
    graph.add_node("critic", critic_node)
    graph.add_node("revise", revise_node)
    graph.add_node("finalize", finalize_node)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "retriever")
    graph.add_edge("retriever", "writer")
    graph.add_edge("writer", "critic")
    graph.add_conditional_edges(
        "critic", after_critic, {"revise": "revise", "finalize": "finalize"}
    )
    graph.add_edge("revise", "critic")
    graph.add_edge("finalize", END)
    return graph.compile()


def run_research(
    question: str,
    llm: LLM,
    search: SearchProvider,
    mode: str = "live",
    fast_llm: LLM | None = None,
    panel_llms: list | None = None,
) -> ResearchResult:
    final = build_graph(llm, search, fast_llm, panel_llms).invoke(
        {"question": question, "log": []}
    )
    return ResearchResult(
        question=question,
        sub_questions=final.get("sub_questions", []),
        sources=final.get("sources", []),
        claims=final.get("claims", []),
        dropped_claims=final.get("dropped_claims", []),
        verification=final.get("stats", VerificationStats()),
        log=final.get("log", []),
        mode=mode,
    )


def stream_research(
    question: str,
    llm: LLM,
    search: SearchProvider,
    mode: str = "live",
    fast_llm: LLM | None = None,
    panel_llms: list | None = None,
):
    """Yield progress events as each agent finishes, then the final result.
    Events: {"type": "log", "node": str, "lines": [str]}
            {"type": "result", "result": ResearchResult}"""
    graph = build_graph(llm, search, fast_llm, panel_llms)
    state: dict = {"question": question, "log": []}
    sent = 0
    for update in graph.stream(state, stream_mode="updates"):
        for node, partial in update.items():
            if partial:
                state.update(partial)
            lines = state.get("log", [])[sent:]
            sent = len(state.get("log", []))
            yield {"type": "log", "node": node, "lines": lines}
    yield {
        "type": "result",
        "result": ResearchResult(
            question=question,
            sub_questions=state.get("sub_questions", []),
            sources=state.get("sources", []),
            claims=state.get("claims", []),
            dropped_claims=state.get("dropped_claims", []),
            verification=state.get("stats", VerificationStats()),
            log=state.get("log", []),
            mode=mode,
        ),
    }
