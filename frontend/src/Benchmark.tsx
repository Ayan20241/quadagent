import { useEffect, useState } from "react";
import { ThemeToggle } from "./theme";

interface Agg {
  questions: number;
  claims: number;
  unsupported: number;
  unsupported_rate: number | null;
  avg_seconds: number | null;
}
interface BenchData {
  mode: string;
  total_questions: number;
  completed_questions: number;
  partial: boolean;
  baseline: Agg;
  quadagent: Agg;
  rows: {
    question: string;
    baseline: { claims: number; unsupported: number };
    quadagent: { claims: number; unsupported: number };
  }[];
}

function pct(rate: number | null) {
  return rate === null ? "—" : `${Math.round(rate * 100)}%`;
}

export default function Benchmark() {
  const [data, setData] = useState<BenchData | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    fetch("/benchmark.json")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setData)
      .catch(() => setMissing(true));
  }, []);

  return (
    <div className="backdrop relative min-h-screen">
      <div className="relative z-10 mx-auto w-full max-w-4xl px-5 pb-16">
        <header className="flex items-center justify-between py-6">
          <a href="/" className="text-lg font-extrabold tracking-tight">
            Quad<span className="text-accent">Agent</span>
          </a>
          <div className="flex items-center gap-4">
            <ThemeToggle />
            <a href="/" className="text-sm text-muted transition hover:text-ink">← Back to research</a>
          </div>
        </header>

        <p className="mt-8 text-xs font-bold tracking-[0.22em] text-accent">PUBLIC BENCHMARK</p>
        <h1 className="font-display mt-3 text-4xl font-semibold leading-tight sm:text-5xl">
          Does verification actually help?
        </h1>
        <p className="mt-4 max-w-2xl leading-7 text-muted">
          Same questions, same retrieved sources, same judge. The baseline is
          a single model writing cited claims once — citation without
          verification. QuadAgent runs the full planner → retriever → writer
          → critic pipeline. The metric: <strong className="text-ink">unsupported claims in the
          published answer</strong>.
        </p>

        {missing && (
          <p className="glass mt-10 rounded-3xl p-6 text-sm text-muted">
            Benchmark in progress — no results published yet.
          </p>
        )}

        {data && (
          <>
            <p className="mt-6 inline-flex rounded-full border border-warn/40 bg-warn/10 px-4 py-1.5 text-xs font-semibold text-warn">
              {data.partial
                ? `Partial results — ${data.completed_questions} of ${data.total_questions} questions completed (${data.mode} mode). Numbers will move as the run continues.`
                : `Complete — ${data.total_questions} questions (${data.mode} mode).`}
            </p>

            <div className="mt-8 grid gap-4 sm:grid-cols-2">
              {[
                { name: "Single-model baseline", agg: data.baseline, accent: false },
                { name: "QuadAgent", agg: data.quadagent, accent: true },
              ].map(({ name, agg, accent }) => (
                <div key={name} className={`glass rounded-3xl p-6 ${accent ? "border-accent/50" : ""}`}>
                  <p className="text-sm font-bold">{name}</p>
                  <p className={`font-display mt-3 text-6xl font-semibold ${accent ? "text-accent" : "text-warn"}`}>
                    {pct(agg.unsupported_rate)}
                  </p>
                  <p className="mt-1 text-xs text-muted">unsupported-claim rate in published answer</p>
                  <p className="mt-4 text-sm text-muted">
                    {agg.unsupported} unsupported of {agg.claims} claims ·{" "}
                    {agg.questions} questions
                    {agg.avg_seconds !== null && ` · avg ${agg.avg_seconds}s`}
                  </p>
                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-line/40">
                    <div
                      className={`h-full rounded-full ${accent ? "bg-accent" : "bg-warn"}`}
                      style={{ width: `${(agg.unsupported_rate ?? 0) * 100}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>

            {data.rows.length > 0 && (
              <div className="glass mt-8 overflow-hidden rounded-3xl">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-line/70 text-xs text-muted">
                      <th className="px-5 py-3 font-semibold">Question</th>
                      <th className="px-3 py-3 font-semibold">Baseline</th>
                      <th className="px-5 py-3 font-semibold">QuadAgent</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rows.map((row, i) => (
                      <tr key={i} className="border-b border-line/40 last:border-0">
                        <td className="px-5 py-3 leading-6">{row.question}</td>
                        <td className="px-3 py-3 whitespace-nowrap text-warn">
                          {row.baseline.unsupported}/{row.baseline.claims} unsupported
                        </td>
                        <td className="px-5 py-3 whitespace-nowrap text-accent">
                          {row.quadagent.unsupported}/{row.quadagent.claims} unsupported
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <p className="mt-8 text-xs leading-5 text-muted">
              Methodology: both systems judged by the same critic entailment
              check plus verbatim citation validation. Harness is open
              source in <span className="font-mono">eval/run_benchmark.py</span> —
              resumable, checkpointed per question, paced for free-tier quotas.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
