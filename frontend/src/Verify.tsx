import { useState } from "react";
import { ThemeToggle } from "./theme";
import { verifyClaim, type VerifyResult } from "./api";

export default function Verify() {
  const [statement, setStatement] = useState("");
  const [demo, setDemo] = useState(false);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<VerifyResult | null>(null);
  const [err, setErr] = useState("");
  async function run() {
    if (!statement.trim() || busy) return;
    setBusy(true); setErr(""); setRes(null);
    try { setRes(await verifyClaim(statement.trim(), demo)); }
    catch { setErr("Verification failed — backend waking up or quota reached. Retry, or tick Sample data."); }
    setBusy(false);
  }
  const color = res?.verdict === "SUPPORTED" ? "text-(--color-good)" : res?.verdict === "CONTRADICTED" ? "text-(--color-bad)" : "text-(--color-warn)";
  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">Claim checker</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Verify a single claim</h1>
      <p className="mt-2 text-sm text-muted">Paste any statement — a WhatsApp forward, a headline, a stat. QuadAgent searches live sources and the 3-model critic panel judges it. Live mode uses quota; Sample data is free and instant.</p>
      <div className="console-panel mt-6 rounded-2xl p-5">
        <textarea value={statement} onChange={(e) => setStatement(e.target.value)} rows={3}
          placeholder="e.g. UPI processed over 20 billion transactions in a single month"
          className="w-full rounded-xl border border-line bg-bg/50 px-3 py-2 text-sm outline-none focus:border-accent" />
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button onClick={run} disabled={busy} className="rounded-full bg-accent px-5 py-2 text-sm font-bold text-bg disabled:opacity-50">
            {busy ? "Verifying…" : "Verify claim"}</button>
          <label className="flex items-center gap-2 text-xs text-muted">
            <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} /> Sample data (free, fake sources)</label>
        </div>
        {err && <p className="mt-3 text-sm text-(--color-bad)">{err}</p>}
      </div>
      {res && (
        <article className="console-panel mt-6 rounded-2xl p-5">
          <p className={`mono-label ${color}`}>{res.verdict}</p>
          <p className="mt-2 font-semibold">{res.statement}</p>
          <p className="mt-2 text-sm text-muted">{res.reason}</p>
          {res.panel_votes && res.panel_votes.length > 0 && (
            <div className="mt-4 space-y-1 text-xs text-muted">
              <p className="mono-label text-accent">Critic panel votes</p>
              {res.panel_votes.map((v, i) => <p key={i}>{v.model}: <b>{v.verdict}</b> — {v.reason}</p>)}
            </div>)}
          {res.sources.length > 0 && (
            <div className="mt-4 space-y-1 text-xs">
              <p className="mono-label text-accent">Sources checked</p>
              {res.sources.map((s, i) => (
                <p key={i}><a href={s.url} target="_blank" rel="noreferrer" className="text-accent underline-offset-2 hover:underline">{s.title}</a>
                {s.quality_label ? <span className="text-muted"> · {s.quality_label}{s.quality_score != null ? ` ${s.quality_score}/100` : ""}</span> : null}</p>))}
            </div>)}
        </article>)}
    </div>
  );
}
