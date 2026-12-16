import { useState } from "react";
import { ThemeToggle } from "./theme";
import type { ResearchResult } from "./api";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://localhost:8000";

function Side({ r }: { r: ResearchResult }) {
  return (
    <article className="console-panel rounded-2xl p-5">
      <h2 className="font-serif text-xl">{r.question}</h2>
      <p className="mt-1 text-xs text-muted">
        {r.claims.length} verified · {r.dropped_claims.length} dropped · {r.sources.length} sources · {r.mode} mode
      </p>
      <p className="mt-3 text-sm leading-6">{r.summary}</p>
      <ul className="mt-3 space-y-2 text-sm">
        {r.claims.map((c, i) => (
          <li key={i} className="rounded-xl border border-line p-3">
            {c.text} <span className="font-mono text-xs text-accent">[{c.source_id}]</span>
          </li>))}
      </ul>
    </article>
  );
}

export default function Compare() {
  const [a, setA] = useState(""); const [b, setB] = useState("");
  const [demo, setDemo] = useState(false); const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [res, setRes] = useState<{ a: ResearchResult; b: ResearchResult;
    rows: { a: string; a_source: string; b: string; b_source: string }[] } | null>(null);

  async function run() {
    setBusy(true); setErr(""); setRes(null);
    try {
      const r = await fetch(`${API}/compare`, { method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_a: a, question_b: b, demo }) });
      if (!r.ok) throw new Error(`Backend ${r.status}`);
      setRes(await r.json());
    } catch (e) { setErr(e instanceof Error ? e.message : "Compare failed"); }
    finally { setBusy(false); }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">Compare mode</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Compare two topics, verified</h1>
      <p className="mt-2 text-sm text-muted">Each side runs the full planner → retriever → writer → critic pipeline. Live mode costs 2 research runs of quota.</p>
      <div className="mt-6 grid gap-3 md:grid-cols-2">
        <input value={a} onChange={(e) => setA(e.target.value)} placeholder="Topic A — e.g. UPI market share in India"
          className="console-panel rounded-2xl px-4 py-3 outline-none" aria-label="Topic A" />
        <input value={b} onChange={(e) => setB(e.target.value)} placeholder="Topic B — e.g. Card payments share in India"
          className="console-panel rounded-2xl px-4 py-3 outline-none" aria-label="Topic B" />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button onClick={run} disabled={busy || !a.trim() || !b.trim()}
          className="rounded-xl bg-accent px-6 py-3 text-sm font-extrabold text-bg disabled:opacity-50">
          {busy ? "Agents comparing…" : "Compare →"}</button>
        <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold">
          <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} className="accent-(--color-accent)" />
          Sample data (zero quota)</label>
        {err && <span className="text-sm text-(--color-bad)">{err}</span>}
      </div>
      {res && (<>
        <div className="mt-8 grid gap-4 lg:grid-cols-2"><Side r={res.a} /><Side r={res.b} /></div>
        <h2 className="mt-10 font-serif text-2xl">Claim comparison table</h2>
        <div className="console-panel mt-4 overflow-x-auto rounded-2xl">
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b border-line">
              <th className="p-3">{res.a.question}</th><th className="p-3">{res.b.question}</th></tr></thead>
            <tbody>{res.rows.map((row, i) => (
              <tr key={i} className="border-b border-line/50 align-top">
                <td className="p-3">{row.a} {row.a_source && <span className="font-mono text-xs text-accent">[{row.a_source}]</span>}</td>
                <td className="p-3">{row.b} {row.b_source && <span className="font-mono text-xs text-accent">[{row.b_source}]</span>}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </>)}
    </div>
  );
}
