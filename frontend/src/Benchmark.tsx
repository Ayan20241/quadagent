import { useEffect, useState } from "react";
import { authHeaders } from "./api";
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
    baseline: { claims: number; unsupported: number; citation_failures?: number };
    quadagent: { claims: number; unsupported: number; citation_failures?: number; caught_by_critic?: number; dropped?: number; drafted?: number };
  }[];
}

interface Metrics {
  uptime_seconds: number;
  total_runs: number;
  runs: Record<string, number>;
  latency_seconds: { avg: number; p50: number; p95: number; samples: number };
  verdicts: Record<string, number>;
  quota_errors: number;
  research_cache: { hit_rate: number; hits: number; misses: number };
  rate_limit_rejected: number;
}

const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  "http://localhost:8000";

function pct(rate: number | null) {
  return rate === null ? "—" : `${Math.round(rate * 100)}%`;
}

export default function Benchmark() {
  const [data, setData] = useState<BenchData | null>(null);
  const [missing, setMissing] = useState(false);
  const [metrics, setMetrics] = useState<Metrics | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/metrics`, { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setMetrics)
      .catch(() => setMetrics(null));
  }, []);

  useEffect(() => {
    fetch("/benchmark.json")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setData)
      .catch(() => setMissing(true));
  }, []);

  return (
    <div className="backdrop relative min-h-screen">
      <div className="relative z-10 mx-auto w-full max-w-4xl px-3 pb-16 sm:px-5">
        <header className="console-panel sticky top-3 z-30 mt-3 flex items-center justify-between gap-3 rounded-2xl px-3 py-2.5 sm:px-4">
          <a href="/" className="flex min-w-0 shrink-0 cursor-pointer items-center gap-3 rounded-xl transition hover:opacity-85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent" aria-label="QuadAgent — go to landing page" title="QuadAgent home">
            <img src="/logo.png" alt="" width={44} height={44} className="h-11 w-11 shrink-0" />
            <span className="leading-none">
              <span className="font-display block text-[1.35rem] font-bold tracking-tight">
                Quad<span className="text-accent italic">Agent</span>
              </span>
              <span className="mono-label mt-1.5 hidden text-[0.55rem] text-muted min-[420px]:block">
                Public benchmark
              </span>
            </span>
          </a>
          <div className="flex shrink-0 items-center gap-1 rounded-full border border-line/70 bg-bg/40 p-1">
            <ThemeToggle className="flex h-8 items-center gap-2 rounded-full px-3 text-xs font-semibold text-muted transition hover:bg-accent/12 hover:text-accent" />
            <span className="h-5 w-px bg-line/70" aria-hidden />
            <a href="/" className="flex h-8 items-center rounded-full px-3 text-xs font-semibold whitespace-nowrap text-muted transition hover:bg-accent/12 hover:text-accent">
              ← <span className="hidden sm:inline">&nbsp;Back to research</span><span className="sm:hidden">&nbsp;Back</span>
            </a>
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

            <section className="console-panel mt-8 rounded-3xl p-6">
              <h2 className="mono-label text-[0.65rem] text-accent">Per-question unsupported rate</h2>
              <div className="mt-4 space-y-4">
                {data.rows.map((row, i) => (
                  <div key={i}>
                    <p className="truncate text-xs text-muted">{row.question}</p>
                    {[["Baseline", row.baseline, "bg-warn"], ["QuadAgent", row.quadagent, "bg-accent"]].map(([name, agg, cls]) => {
                      const a = agg as { claims: number; unsupported: number };
                      const rate = a.claims ? a.unsupported / a.claims * 100 : 0;
                      return (<div key={String(name)} className="mt-1 flex items-center gap-2 text-xs">
                        <span className="w-20 shrink-0 font-semibold">{String(name)}</span>
                        <span className="h-2.5 flex-1 overflow-hidden rounded-full bg-line/40">
                          <span className={`block h-full rounded-full ${cls}`} style={{ width: `${rate}%` }} /></span>
                        <span className="w-14 shrink-0 font-mono text-muted">{Math.round(rate)}% ({a.unsupported}/{a.claims})</span>
                      </div>); })}
                  </div>))}
              </div>
            </section>

            <section className="console-panel mt-6 rounded-3xl p-6">
              <h2 className="mono-label text-[0.65rem] text-accent">Error taxonomy · completed questions</h2>
              <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
                {[
                  ["Baseline citation failures", data.rows.reduce((a, r) => a + (r.baseline.citation_failures ?? 0), 0)],
                  ["QuadAgent citation failures", data.rows.reduce((a, r) => a + (r.quadagent.citation_failures ?? 0), 0)],
                  ["Caught by critic", data.rows.reduce((a, r) => a + (r.quadagent.caught_by_critic ?? 0), 0)],
                  ["Dropped + disclosed", data.rows.reduce((a, r) => a + (r.quadagent.dropped ?? 0), 0)],
                ].map(([label, value]) => (
                  <div key={String(label)}><div className="font-display text-3xl font-bold">{value}</div>
                    <div className="mt-1 text-xs text-muted">{label}</div></div>))}
              </div>
              <p className="mt-4 text-xs leading-5 text-muted">
                Failure modes observed so far: fabricated/mismatched quotes (citation check),
                attribution overreach — claim adds a source or scope the quote never states
                (critic UNSUPPORTED), and claims that survive revision rounds unresolved
                (dropped + disclosed, never published).
              </p>
            </section>

            <section className="console-panel mt-6 rounded-3xl p-6">
              <h2 className="mono-label text-[0.65rem] text-accent">Ablations · demo-verified, live arms quota-paced</h2>
              <div className="mt-4 overflow-hidden rounded-2xl border border-line/60">
                <table className="w-full text-left text-sm">
                  <thead><tr className="border-b border-line/60 text-xs text-muted">
                    <th className="px-4 py-2.5">Configuration</th><th className="px-4 py-2.5">Unsupported (demo, 1 question)</th><th className="px-4 py-2.5">Live status</th></tr></thead>
                  <tbody>
                    {[["No critic (citation check only)", "33% (1/3)", "harness ready"],
                      ["Single-judge critic", "0% (0/3)", "main benchmark arm"],
                      ["3-model critic panel", "0% (0/3)", "production; live arm pending quota"]].map(([a, b, c]) => (
                      <tr key={a} className="border-b border-line/40 last:border-0">
                        <td className="px-4 py-2.5 font-semibold">{a}</td><td className="px-4 py-2.5">{b}</td>
                        <td className="px-4 py-2.5 text-muted">{c}</td></tr>))}
                  </tbody></table>
              </div>
              <p className="mt-3 text-xs text-muted">Demo numbers use the built-in sample pipeline with a planted overstatement — they verify the harness, not real-world quality. Live ablation arms run as Groq quota allows.</p>
            </section>

            {metrics && (
              <section className="console-panel mt-10 rounded-3xl p-6">
                <h2 className="mono-label text-[0.65rem] text-accent">
                  Live system metrics · since last deploy
                </h2>
                <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
                  {[
                    ["Research runs", String(metrics.total_runs)],
                    ["Latency p50 / p95", `${metrics.latency_seconds.p50}s / ${metrics.latency_seconds.p95}s`],
                    ["Cache hit rate", `${Math.round(metrics.research_cache.hit_rate * 100)}%`],
                    ["Quota errors", String(metrics.quota_errors)],
                    ["Claims supported", String(metrics.verdicts.supported ?? 0)],
                    ["Claims rejected", String((metrics.verdicts.unsupported ?? 0) + (metrics.verdicts.contradicted ?? 0))],
                    ["Rate-limit rejects", String(metrics.rate_limit_rejected)],
                    ["Uptime", `${Math.floor(metrics.uptime_seconds / 60)}m`],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <div className="font-display text-2xl font-bold">{value}</div>
                      <div className="mt-1 text-xs text-muted">{label}</div>
                    </div>
                  ))}
                </div>
                <p className="mt-4 text-xs leading-5 text-muted">
                  From the signed-in-only <span className="font-mono">/metrics</span> endpoint —
                  process-local counters, reset on redeploy (free-tier scope, stated honestly).
                </p>
              </section>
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
