import { useEffect, useState } from "react";
import { ThemeToggle } from "./theme";
import { authHeaders } from "./api";
const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://localhost:8000";
interface M { uptime_seconds: number; total_runs: number; runs: Record<string, number>;
  latency_seconds: { avg: number; p50: number; p95: number; samples: number };
  verdicts: Record<string, number>; errors: number; quota_errors: number;
  research_cache: { hit_rate: number; hits: number; misses: number; size: number };
  search_cache: { hit_rate: number };
  agent_latency_seconds?: Record<string, { avg: number; p95: number; samples: number }>;
  tokens?: Record<string, number>; est_cost_usd?: number; rate_limit_rejected: number }
function Bar({ label, value, max, suffix }: { label: string; value: number; max: number; suffix: string }) {
  return (<div>
    <div className="flex justify-between text-xs"><span className="font-semibold capitalize">{label}</span>
      <span className="font-mono text-muted">{value}{suffix}</span></div>
    <div className="mt-1 h-2.5 overflow-hidden rounded-full bg-line/40">
      <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${max ? Math.min(100, value / max * 100) : 0}%` }} />
    </div></div>);
}
export default function Metrics() {
  const [m, setM] = useState<M | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { const load = () => fetch(`${API_BASE}/metrics`, { headers: authHeaders() }).then(r => r.ok ? r.json() : Promise.reject()).then(setM).catch(() => setErr(true));
    load(); const t = setInterval(load, 15000); return () => clearInterval(t); }, []);
  const agents = Object.entries(m?.agent_latency_seconds ?? {});
  const maxAgent = Math.max(0.01, ...agents.map(([, v]) => v.avg));
  const verdicts = Object.entries(m?.verdicts ?? {});
  const maxVerdict = Math.max(1, ...verdicts.map(([, v]) => v));
  return (<div className="backdrop dashboard-dark dashboard-page relative min-h-screen"><div className="relative z-10 mx-auto w-full max-w-4xl px-3 pb-16 sm:px-5">
    <header className="console-panel sticky top-3 z-30 mt-3 flex items-center justify-between gap-3 rounded-2xl px-3 py-2.5 sm:px-4">
      <a href="/" className="flex items-center gap-3" aria-label="QuadAgent home">
        <img src="/logo.png" alt="" width={44} height={44} className="h-11 w-11" />
        <span className="font-display text-[1.35rem] font-bold">Quad<span className="text-accent italic">Agent</span></span></a>
      <span className="flex items-center gap-1 rounded-full border border-line/70 bg-bg/40 p-1">
        <ThemeToggle className="flex h-8 items-center gap-2 rounded-full px-3 text-xs font-semibold text-muted hover:bg-accent/12 hover:text-accent" />
        <a href="/benchmark" className="flex h-8 items-center rounded-full px-3 text-xs font-semibold text-muted hover:bg-accent/12 hover:text-accent">Benchmark</a>
      </span></header>
    <p className="mt-8 text-xs font-bold tracking-[0.22em] text-accent">OBSERVABILITY</p>
    <h1 className="font-display mt-3 text-4xl font-semibold sm:text-5xl">Cost &amp; latency, in the open.</h1>
    <p className="mt-4 max-w-2xl leading-7 text-muted">Live counters from the signed-in-only <span className="font-mono">/metrics</span> endpoint,
      refreshed every 15s. Process-local since last deploy — free-tier scope, stated honestly. Estimated cost is $0 on Groq/Tavily free tiers.</p>
    {err && <p className="glass mt-10 rounded-3xl p-6 text-sm text-muted">Metrics unavailable — sign in first (metrics are private), or backend is waking from sleep (~50s).</p>}
    {m && (<>
      <div className="mt-8 grid grid-cols-2 gap-4 sm:grid-cols-4">
        {[["Research runs", m.total_runs], ["Latency p50", `${m.latency_seconds.p50}s`],
          ["Latency p95", `${m.latency_seconds.p95}s`], ["Cache hit rate", `${Math.round(m.research_cache.hit_rate*100)}%`],
          ["LLM calls", m.tokens?.llm_calls ?? 0], ["Searches", m.tokens?.searches ?? 0],
          ["Tokens (prompt+completion)", (m.tokens?.prompt ?? 0) + (m.tokens?.completion ?? 0)],
          ["Est. cost", `$${(m.est_cost_usd ?? 0).toFixed(2)}`],
          ["Quota errors", m.quota_errors], ["Rate-limit rejects", m.rate_limit_rejected],
          ["Uptime", `${Math.floor(m.uptime_seconds/60)}m`], ["Errors", m.errors],
        ].map(([label, value]) => (
          <div key={String(label)} className="glass rounded-3xl p-5">
            <div className="font-display text-3xl font-bold">{value}</div>
            <div className="mt-1 text-xs text-muted">{label}</div></div>))}
      </div>
      <section className="console-panel mt-8 rounded-3xl p-6">
        <h2 className="mono-label text-[0.65rem] text-accent">Per-agent latency (avg seconds)</h2>
        <div className="mt-4 space-y-3">
          {agents.length ? agents.map(([n, v]) => <Bar key={n} label={`${n} · p95 ${v.p95}s · ${v.samples} samples`} value={v.avg} max={maxAgent} suffix="s" />)
            : <p className="text-sm text-muted">No runs recorded since deploy — run a research question first.</p>}
        </div></section>
      <section className="console-panel mt-6 rounded-3xl p-6">
        <h2 className="mono-label text-[0.65rem] text-accent">Critic verdict distribution</h2>
        <div className="mt-4 space-y-3">
          {verdicts.length ? verdicts.map(([n, v]) => <Bar key={n} label={n.replaceAll("_", " ")} value={v} max={maxVerdict} suffix="" />)
            : <p className="text-sm text-muted">No verdicts yet.</p>}
        </div></section>
    </>)}
  </div></div>);
}
