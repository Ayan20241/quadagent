"""LangGraph orchestration:
planner -> retriever -> writer -> critic -> (revise loop) -> report.

The critic reviews every claim. Rejected claims go back to the writer with
the critic's reasons, up to budgets.max_revision_rounds times. Claims that
never pass are dropped and disclosed. Only SUPPORTED claims reach the
report."""
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import critic, planner, retriever, writer
from app.config import Budgets, settings
from app.llm import LLM
from app.models import (
    CONTRADICTED,
    NEEDS_MORE_EVIDENCE,
    SUPPORTED,
    UNSUPPORTED,
    Claim,
    ResearchResult,
    RunStats,
    Source,
    VerificationStats,
)
from app.search import CountingSearch, SearchProvider
from app.semantic import rank_sources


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


def build_graph(llm: LLM, search: SearchProvider, fast_llm: LLM | None = None, panel_llms: list | None = None, document: list[Source] | None = None, web_search: bool = True, budgets: Budgets | None = None):
    budgets = budgets or Budgets()
    fast = fast_llm or llm
    def planner_node(state: RunState) -> RunState:
        subs = planner.plan(fast, state["question"], budgets.max_sub_questions)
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
        sources = list(document or [])
        if web_search:
            sources += retriever.retrieve(search, state["sub_questions"], budgets.max_sources_per_question)
        # Semantic ranking: writer sees the most relevant sources first
        # (it reads the top of the store), IDs assigned after ranking.
        sources = rank_sources(
            sources, [state["question"]] + list(state["sub_questions"])
        )
        for i, source in enumerate(sources):
            source.id = f"S{i + 1}"
        doc_note = f" ({len(document)} from your document)" if document else ""
        return {
            "sources": sources,
            "log": state.get("log", [])
            + [f"Retriever: collected {len(sources)} sources{doc_note}, semantically ranked"],
        }

    def writer_node(state: RunState) -> RunState:
        draft = writer.write(llm, state["question"], state["sources"], budgets.max_claims)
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
            fresh = rank_sources(fresh, [c.text for c in needy])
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
                f"Did not pass critic after {budgets.max_revision_rounds} "
                f"revision rounds ({claim.verdict}: {claim.verdict_reason})"
            )
        stats = state["stats"]
        stats.dropped = len(state.get("dropped_claims", [])) + len(leftover)
        # Claim confidence: panel agreement (50) + source quality (30)
        # + quote specificity (20). Display signal, not a verdict input.
        by_id = {s.id: s for s in state.get("sources", [])}
        for claim in state.get("claims", []):
            votes = claim.panel_votes or []
            agree = (
                sum(1 for v in votes if v["verdict"] == SUPPORTED) / len(votes)
                if votes else 1.0
            )
            quality = (by_id.get(claim.source_id).quality_score or 55) / 100                 if by_id.get(claim.source_id) else 0.55
            quote_words = len(claim.quote.split())
            specificity = min(1.0, quote_words / 18)
            claim.confidence = round(
                100 * (0.5 * agree + 0.3 * quality + 0.2 * specificity)
            )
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
        if state["pending"] and state["round"] < budgets.max_revision_rounds:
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


def _collect_stats(started: float, llms: list, search, agent_seconds=None) -> RunStats:
    models: list[str] = []
    calls = 0
    prompt_tokens = completion_tokens = 0
    for llm in llms:
        if llm is None:
            continue
        calls += getattr(llm, "calls", 0)
        prompt_tokens += getattr(llm, "prompt_tokens", 0)
        completion_tokens += getattr(llm, "completion_tokens", 0)
        for m in getattr(llm, "models_used", []):
            if m not in models:
                models.append(m)
    return RunStats(
        seconds=round(time.time() - started, 1),
        llm_calls=calls,
        searches=getattr(search, "searches", 0),
        models_used=models,
        agent_seconds={k: round(v, 2) for k, v in (agent_seconds or {}).items()},
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        est_cost_usd=0.0,  # Groq/Tavily free tiers; hook for paid pricing
    )


TEMPLATES = {"standard", "market", "exam", "news"}

def _summary(claims: list[Claim], template: str = "standard") -> str:
    """Extractive summary: the verified claims themselves, joined.
    No LLM paraphrase — a summary must not introduce unverified wording.
    Templates only re-frame verified claims with section labels."""
    if not claims:
        return ""
    if template == "market":
        nums = [c.text for c in claims if any(ch.isdigit() for ch in c.text)]
        rest = [c.text for c in claims if c.text not in nums]
        parts = ["MARKET BRIEF — Key numbers: " + " ".join(nums[:3])]
        if rest: parts.append("Context: " + " ".join(rest[:2]))
        return " ".join(parts)
    if template == "exam":
        return "EXAM NOTES — Remember: " + " • ".join(c.text for c in claims[:5])
    if template == "news":
        return "NEWS SUMMARY — Latest verified: " + " ".join(c.text for c in claims[:3])
    return " ".join(c.text for c in claims[:4])


def run_research(
    question: str,
    llm: LLM,
    search: SearchProvider,
    mode: str = "live",
    fast_llm: LLM | None = None,
    panel_llms: list | None = None,
    document: list[Source] | None = None,
    web_search: bool = True,
    deep: bool = False,
    template: str = "standard",
) -> ResearchResult:
    started = time.time()
    counting = CountingSearch(search)
    graph = build_graph(llm, counting, fast_llm, panel_llms, document, web_search, Budgets(deep))
    final: dict = {"question": question, "log": []}
    agent_seconds: dict[str, float] = {}
    node_started = time.time()
    for update in graph.stream(final, stream_mode="updates"):
        for node, partial in update.items():
            agent_seconds[node] = agent_seconds.get(node, 0) + (time.time() - node_started)
            node_started = time.time()
            if partial:
                final.update(partial)
    return ResearchResult(
        question=question,
        sub_questions=final.get("sub_questions", []),
        sources=final.get("sources", []),
        claims=final.get("claims", []),
        dropped_claims=final.get("dropped_claims", []),
        verification=final.get("stats", VerificationStats()),
        stats=_collect_stats(started, [llm, fast_llm] + (panel_llms or []), counting, agent_seconds),
        summary=_summary(final.get("claims", []), template),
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
    document: list[Source] | None = None,
    web_search: bool = True,
    deep: bool = False,
    template: str = "standard",
):
    """Yield progress events as each agent finishes, then the final result.
    Events: {"type": "log", "node": str, "lines": [str]}
            {"type": "result", "result": ResearchResult}"""
    started = time.time()
    counting = CountingSearch(search)
    graph = build_graph(llm, counting, fast_llm, panel_llms, document, web_search, Budgets(deep))
    state: dict = {"question": question, "log": []}
    sent = 0
    agent_seconds: dict[str, float] = {}
    node_started = time.time()
    for update in graph.stream(state, stream_mode="updates"):
        for node, partial in update.items():
            agent_seconds[node] = agent_seconds.get(node, 0) + (time.time() - node_started)
            node_started = time.time()
            if partial:
                state.update(partial)
            lines = state.get("log", [])[sent:]
            sent = len(state.get("log", []))
            yield {"type": "log", "node": node, "lines": lines}
            # Streaming claims: draft claims surface the moment the writer
            # (or a revision) produces them, before the critic rules.
            if node in ("writer", "revise") and partial and partial.get("pending"):
                yield {"type": "claims", "node": node,
                       "claims": [c.model_dump() for c in partial["pending"]]}
    yield {
        "type": "result",
        "result": ResearchResult(
            question=question,
            sub_questions=state.get("sub_questions", []),
            sources=state.get("sources", []),
            claims=state.get("claims", []),
            dropped_claims=state.get("dropped_claims", []),
            verification=state.get("stats", VerificationStats()),
            stats=_collect_stats(started, [llm, fast_llm] + (panel_llms or []), counting, agent_seconds),
            summary=_summary(state.get("claims", []), template),
            log=state.get("log", []),
            mode=mode,
        ),
    }
