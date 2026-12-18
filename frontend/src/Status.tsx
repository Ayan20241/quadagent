import { useEffect, useState } from "react";
import { ThemeToggle } from "./theme";
import { getHealth, getFeatures, type Health, type Features } from "./api";

const LABELS: [keyof Features, string, string][] = [
  ["shareable_links", "Shareable report links", "Supabase persistence"],
  ["watch_topics", "Watch topics + automation", "Timers, diffs, alerts"],
  ["accounts", "Accounts (Google + magic link)", "Supabase Auth"],
  ["email_alerts", "Email alerts", "Pending: Resend key in Render env (docs/EMAIL_ALERTS.md)"],
  ["redis_cache", "Redis cache", "Pending: Upstash signup (docs/REDIS_SETUP.md)"],
  ["pgvector", "pgvector embeddings", "Pending: SQL paste (docs/PGVECTOR_SETUP.md)"],
];

export default function Status() {
  const [health, setHealth] = useState<Health | null>(null);
  const [features, setFeatures] = useState<Features | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    Promise.all([getHealth(), getFeatures()])
      .then(([h, f]) => { setHealth(h); setFeatures(f); })
      .catch(() => setErr("Backend unreachable — free tier may be waking up (~50s). Refresh in a minute."));
  }, []);
  return (
    <div className="dashboard-dark dashboard-page"><div className="mx-auto max-w-3xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">System status</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Status &amp; features</h1>
      {err && <p className="mt-4 text-sm text-(--color-warn)">{err}</p>}
      {health && (
        <div className="console-panel mt-6 rounded-2xl p-5 text-sm">
          <p><span className="mr-2 inline-block h-2.5 w-2.5 rounded-full bg-(--color-good)" />
            Backend <b>{health.status}</b> · Live research {health.live_ready ? "ready" : "not configured"} · Persistence {health.persistence ? "on (Supabase)" : "off"}</p>
        </div>)}
      {features && (
        <div className="mt-4 space-y-2">
          {LABELS.map(([key, name, note]) => (
            <div key={key} className="console-panel flex items-center justify-between gap-3 rounded-2xl px-5 py-3 text-sm">
              <span><b>{name}</b><span className="block text-xs text-muted">{features[key] ? note.split("Pending")[0] : note}</span></span>
              <span className={`mono-label ${features[key] ? "text-(--color-good)" : "text-(--color-warn)"}`}>{features[key] ? "Live" : "Pending"}</span>
            </div>))}
          <p className="px-1 text-xs text-muted">Retrieval: {features.embeddings}. Pending = code ready, waiting on setup — never shown as working.</p>
        </div>)}
      <p className="mt-6 text-xs text-muted">
        <a href="/metrics" className="text-accent hover:underline">Metrics</a> · <a href="/benchmark" className="text-accent hover:underline">Benchmark</a> · <a href="/api-docs" className="text-accent hover:underline">API docs</a>
      </p>
    </div></div>
  );
}
