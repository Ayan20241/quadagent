import { useEffect, useRef, useState } from "react";
import {
  followUp,
  streamResearch,
  type Claim,
  type ResearchResult,
  type Source,
} from "./api";

const AGENTS = [
  { node: "planner", name: "Planner", role: "Breaks the question down" },
  { node: "retriever", name: "Retriever", role: "Collects sources" },
  { node: "writer", name: "Writer", role: "Drafts cited claims" },
  { node: "critic", name: "Critic", role: "Tries to disprove every claim" },
] as const;

const EXAMPLES = [
  "What is the current market share of UPI in India?",
  "How effective are heat pumps in cold climates?",
  "What caused the 2024 global IT outage?",
];

type Phase = "ask" | "running" | "done";

interface HistoryItem {
  question: string;
  at: string;
  result: ResearchResult;
}

function loadHistory(): HistoryItem[] {
  try {
    return JSON.parse(localStorage.getItem("quadagent-history") ?? "[]");
  } catch {
    return [];
  }
}

export default function App() {
  const [question, setQuestion] = useState("");
  const [demo, setDemo] = useState(false);
  const [phase, setPhase] = useState<Phase>("ask");
  const [activeNode, setActiveNode] = useState<string>("");
  const [doneNodes, setDoneNodes] = useState<Set<string>>(new Set());
  const [log, setLog] = useState<string[]>([]);
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Claim | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>(loadHistory);
  const [chat, setChat] = useState<{ q: string; a: string; covered: boolean }[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [log]);

  async function run(q: string) {
    const trimmed = q.trim();
    if (!trimmed || phase === "running") return;
    setPhase("running");
    setResult(null);
    setChat([]);
    setSelected(null);
    setError("");
    setLog([]);
    setDoneNodes(new Set());
    setActiveNode("planner");
    try {
      await streamResearch(trimmed, demo, (event) => {
        if (event.type === "log") {
          setLog((prev) => [...prev, ...event.lines]);
          setDoneNodes((prev) => new Set(prev).add(event.node));
          const order = ["planner", "retriever", "writer", "critic", "revise", "critic", "finalize"];
          const next = order[order.indexOf(event.node) + 1];
          setActiveNode(event.node === "revise" ? "writer" : (next ?? ""));
        } else if (event.type === "result") {
          setResult(event.result);
          setPhase("done");
          setActiveNode("");
          const item: HistoryItem = {
            question: trimmed,
            at: new Date().toISOString(),
            result: event.result,
          };
          setHistory((prev) => {
            const next = [item, ...prev].slice(0, 20);
            localStorage.setItem("quadagent-history", JSON.stringify(next));
            return next;
          });
        } else {
          setError(event.message);
          setPhase("ask");
        }
      });
    } catch (e) {
      setError(
        e instanceof Error
          ? `Could not reach the backend (${e.message}). Is it running on port 8000?`
          : "Something went wrong.",
      );
      setPhase("ask");
    }
  }

  async function askFollowup() {
    const q = chatInput.trim();
    if (!q || !result || chatBusy) return;
    setChatBusy(true);
    setChatInput("");
    try {
      const ans = await followUp(q, result, demo);
      setChat((prev) => [...prev, { q, a: ans.answer, covered: ans.covered }]);
    } catch {
      setChat((prev) => [
        ...prev,
        { q, a: "Could not reach the backend for that follow-up.", covered: true },
      ]);
    } finally {
      setChatBusy(false);
    }
  }

  const sourceById = new Map<string, Source>(
    (result?.sources ?? []).map((s) => [s.id, s]),
  );
  const v = result?.verification;

  return (
    <div className="mx-auto min-h-screen w-full max-w-3xl px-5 py-10">
      <header className="mb-10 flex items-baseline justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">
            Quad<span className="text-accent">Agent</span>
          </h1>
          <p className="mt-1 text-sm text-muted">
            Research where every claim must survive its critic.
          </p>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={demo}
            onChange={(e) => setDemo(e.target.checked)}
            className="accent-[#5ecdc8]"
          />
          Demo mode
        </label>
      </header>

      <div className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && run(question)}
          placeholder="What do you want researched?"
          className="min-w-0 flex-1 rounded-full border border-line bg-card px-5 py-3 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
        />
        <button
          onClick={() => run(question)}
          disabled={phase === "running"}
          className="shrink-0 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-bg transition hover:brightness-110 disabled:opacity-50"
        >
          {phase === "running" ? "Researching…" : "Research"}
        </button>
      </div>

      {phase === "ask" && !result && (
        <div className="mt-4 flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              onClick={() => {
                setQuestion(ex);
                run(ex);
              }}
              className="rounded-full border border-line px-4 py-2 text-xs text-muted transition hover:border-accent hover:text-ink"
            >
              {ex}
            </button>
          ))}
        </div>
      )}

      {error && (
        <p className="mt-5 rounded-xl border border-bad/40 bg-bad/10 px-4 py-3 text-sm text-bad">
          {error}
        </p>
      )}

      {(phase === "running" || result) && (
        <section className="rise mt-8">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {AGENTS.map((agent) => {
              const active = activeNode === agent.node && phase === "running";
              const done = doneNodes.has(agent.node);
              return (
                <div
                  key={agent.node}
                  className={`rounded-2xl border p-4 transition ${
                    active
                      ? "border-accent bg-card shadow-[0_0_24px_rgba(94,205,200,0.15)]"
                      : "border-line bg-card/60"
                  }`}
                >
                  <p className="flex items-center gap-2 text-sm font-semibold">
                    {agent.name}
                    {active && (
                      <span className="pulse-dot inline-block h-2 w-2 rounded-full bg-accent" />
                    )}
                    {done && !active && <span className="text-good">✓</span>}
                  </p>
                  <p className="mt-1 text-xs text-muted">{agent.role}</p>
                </div>
              );
            })}
          </div>

          <div
            ref={logRef}
            className="mt-4 max-h-44 overflow-y-auto rounded-2xl border border-line bg-card/40 px-4 py-3 font-mono text-xs leading-6 text-muted"
          >
            {log.map((line, i) => (
              <p key={i} className={line.includes("✗") ? "text-bad" : ""}>
                {line}
              </p>
            ))}
            {phase === "running" && <p className="text-accent">Working…</p>}
          </div>
        </section>
      )}

      {result && v && (
        <section className="rise mt-8">
          <div className="rounded-2xl border border-line bg-card p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-lg font-semibold">Verified report</h2>
              <span className="rounded-full border border-line px-3 py-1 text-xs text-muted">
                {result.mode} mode
              </span>
            </div>
            <p className="mt-2 text-sm text-muted">
              {v.claims_checked} claims checked ·{" "}
              <span className="text-good">{v.supported} supported</span> ·{" "}
              <span className="text-warn">{v.unsupported} unsupported</span> ·{" "}
              <span className="text-bad">{v.contradicted} contradicted</span> ·{" "}
              {v.dropped} dropped · {v.revision_rounds} revision round
              {v.revision_rounds === 1 ? "" : "s"}
            </p>
            <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-line/40">
              <div
                className="h-full rounded-full bg-accent transition-all"
                style={{
                  width: `${
                    v.claims_checked
                      ? Math.round((v.supported / v.claims_checked) * 100)
                      : 0
                  }%`,
                }}
              />
            </div>

            <ul className="mt-5 space-y-3">
              {result.claims.map((claim, i) => (
                <li key={i} className="text-sm leading-6">
                  {claim.text}{" "}
                  <button
                    onClick={() =>
                      setSelected(selected === claim ? null : claim)
                    }
                    className="rounded-md bg-accent/15 px-1.5 py-0.5 text-xs font-semibold text-accent transition hover:bg-accent/30"
                  >
                    [{claim.source_id}]
                  </button>
                  {selected === claim && sourceById.get(claim.source_id) && (
                    <div className="rise mt-2 rounded-xl border border-line bg-bg/60 p-4 text-xs leading-5">
                      <p className="text-muted">Supporting quote</p>
                      <p className="mt-1 italic">“{claim.quote}”</p>
                      <p className="mt-3 text-muted">Critic verdict</p>
                      <p className="mt-1">
                        <span className="font-semibold text-good">
                          {claim.verdict}
                        </span>{" "}
                        — {claim.verdict_reason}
                      </p>
                      <a
                        href={sourceById.get(claim.source_id)!.url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-3 inline-block text-accent underline-offset-2 hover:underline"
                      >
                        {sourceById.get(claim.source_id)!.title} ↗
                      </a>
                    </div>
                  )}
                </li>
              ))}
              {result.claims.length === 0 && (
                <li className="text-sm text-muted">
                  No claim survived verification. That is the system working —
                  try a more specific question.
                </li>
              )}
            </ul>

            <div className="mt-6 border-t border-line pt-4">
              <h3 className="text-sm font-semibold text-muted">
                Ask a follow-up
              </h3>
              <p className="mt-1 text-xs text-muted">
                Answers come only from the verified claims above — no new
                unverified facts.
              </p>
              {chat.map((turn, i) => (
                <div key={i} className="mt-3 space-y-1.5 text-sm leading-6">
                  <p className="text-muted">You: {turn.q}</p>
                  <p>
                    {turn.answer}
                    {!turn.covered && (
                      <button
                        onClick={() => { setQuestion(turn.q); run(turn.q); }}
                        className="ml-2 rounded-full border border-accent px-3 py-0.5 text-xs font-semibold text-accent transition hover:bg-accent/15"
                      >
                        Research this fresh
                      </button>
                    )}
                  </p>
                </div>
              ))}
              <div className="mt-3 flex gap-2">
                <input
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && askFollowup()}
                  placeholder="e.g. What does claim 1 mean?"
                  className="min-w-0 flex-1 rounded-full border border-line bg-bg px-4 py-2 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
                />
                <button
                  onClick={askFollowup}
                  disabled={chatBusy}
                  className="shrink-0 rounded-full border border-accent px-4 py-2 text-sm font-semibold text-accent transition hover:bg-accent/15 disabled:opacity-50"
                >
                  {chatBusy ? "Thinking…" : "Ask"}
                </button>
              </div>
            </div>

            {result.dropped_claims.length > 0 && (
              <div className="mt-6 border-t border-line pt-4">
                <h3 className="text-sm font-semibold text-muted">
                  Dropped claims (disclosed)
                </h3>
                <ul className="mt-2 space-y-2">
                  {result.dropped_claims.map((claim, i) => (
                    <li key={i} className="text-xs leading-5 text-muted">
                      <span className="line-through">{claim.text}</span>
                      <span className="text-bad"> — {claim.drop_reason}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="mt-6 border-t border-line pt-4">
              <h3 className="text-sm font-semibold text-muted">Sources</h3>
              <ol className="mt-2 space-y-1.5">
                {result.sources.map((s) => (
                  <li key={s.id} className="text-xs text-muted">
                    <span className="font-semibold text-accent">[{s.id}]</span>{" "}
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="underline-offset-2 hover:text-ink hover:underline"
                    >
                      {s.title}
                    </a>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>
      )}

      {history.length > 0 && phase !== "running" && (
        <section className="mt-10">
          <h2 className="text-sm font-semibold text-muted">Past research</h2>
          <div className="mt-3 space-y-2">
            {history.map((item, i) => (
              <button
                key={i}
                onClick={() => {
                  setQuestion(item.question);
                  setResult(item.result);
                  setLog(item.result.log);
                  setPhase("done");
                  setSelected(null);
                }}
                className="flex w-full items-center justify-between rounded-xl border border-line bg-card/50 px-4 py-3 text-left text-sm transition hover:border-accent"
              >
                <span className="min-w-0 truncate">{item.question}</span>
                <span className="ml-4 shrink-0 text-xs text-muted">
                  {item.result.verification.supported} verified ·{" "}
                  {new Date(item.at).toLocaleDateString()}
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      <footer className="mt-14 text-center text-xs text-muted">
        QuadAgent — planner · retriever · writer · critic. No claim ships
        unverified.
      </footer>
    </div>
  );
}
