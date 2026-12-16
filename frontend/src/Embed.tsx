import { useState } from "react";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://localhost:8000";

/** Embeddable verify widget: /embed?claim=... — iframe-friendly, compact. */
export default function Embed() {
  const params = new URLSearchParams(window.location.search);
  const [claim, setClaim] = useState(params.get("claim") ?? "");
  const [busy, setBusy] = useState(false);
  const [out, setOut] = useState<{ verdict?: string; reason?: string } | null>(null);
  const [err, setErr] = useState("");
  const snippet = `<iframe src="https://quadagent.vercel.app/embed" width="420" height="320" style="border:1px solid #3A4F6E;border-radius:16px" title="QuadAgent claim verifier"></iframe>`;

  async function verify() {
    if (!claim.trim()) return;
    setBusy(true); setErr(""); setOut(null);
    try {
      const r = await fetch(`${API}/verify`, { method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ statement: claim, demo: params.get("demo") === "1" }) });
      if (!r.ok) throw new Error(`Backend ${r.status}`);
      setOut(await r.json());
    } catch (e) { setErr(e instanceof Error ? e.message : "Verify failed"); }
    finally { setBusy(false); }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-6">
      <p className="mono-label text-accent">QuadAgent · claim verifier</p>
      <textarea value={claim} onChange={(e) => setClaim(e.target.value)} rows={3}
        placeholder="Paste a claim to verify against live sources…"
        className="console-panel mt-3 w-full rounded-2xl p-3 text-sm outline-none"
        aria-label="Claim to verify" />
      <button onClick={verify} disabled={busy || !claim.trim()}
        className="mt-3 w-full rounded-xl bg-accent px-4 py-3 text-sm font-extrabold text-bg disabled:opacity-50">
        {busy ? "Critic checking…" : "Verify claim →"}</button>
      {err && <p className="mt-3 text-sm text-(--color-bad)">{err}</p>}
      {out && (
        <div className="console-panel mt-4 rounded-2xl p-4 text-sm">
          <p className="font-bold">{out.verdict ?? "Verdict unavailable"}</p>
          {out.reason && <p className="mt-1 text-muted">{out.reason}</p>}
        </div>)}
      <details className="mt-6 text-xs text-muted">
        <summary className="cursor-pointer font-semibold">Embed this widget on your site</summary>
        <pre className="mt-2 overflow-x-auto rounded-xl border border-line p-3">{snippet}</pre>
        <button className="mt-2 rounded-full border border-line px-3 py-1 font-semibold"
          onClick={() => navigator.clipboard.writeText(snippet)}>Copy snippet</button>
      </details>
      <p className="mt-4 text-xs text-muted">
        Powered by <a href="/" className="font-semibold text-accent">QuadAgent</a> — every claim must survive its critic.
      </p>
    </div>
  );
}
