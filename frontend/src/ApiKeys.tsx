import { useCallback, useEffect, useState } from "react";
import { ThemeToggle } from "./theme";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://localhost:8000";

function token(): string {
  try {
    const s = JSON.parse(localStorage.getItem("quadagent-session") ?? "null");
    return s?.access_token ?? "";
  } catch { return ""; }
}

interface KeyMeta { id: string; label: string; created_at: string }

export default function ApiKeys() {
  const [keys, setKeys] = useState<KeyMeta[]>([]);
  const [label, setLabel] = useState("");
  const [fresh, setFresh] = useState("");
  const [err, setErr] = useState("");
  const headers = { "Content-Type": "application/json",
    ...(token() ? { Authorization: `Bearer ${token()}` } : {}) };

  const load = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api-keys`, { headers });
      if (r.status === 401) { setErr("Sign in on the home page first — keys belong to your account."); return; }
      const d = await r.json(); setKeys(d.keys ?? []);
    } catch { setErr("Backend unreachable — it may be waking up."); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function create() {
    setErr(""); setFresh("");
    const r = await fetch(`${API}/api-keys`, { method: "POST", headers,
      body: JSON.stringify({ label }) });
    if (!r.ok) { setErr(r.status === 401 ? "Sign in first." : `Failed (${r.status})`); return; }
    const d = await r.json();
    setFresh(d.key); setLabel(""); void load();
  }
  async function revoke(id: string) {
    await fetch(`${API}/api-keys/${id}`, { method: "DELETE", headers });
    void load();
  }

  return (
    <div className="dashboard-dark dashboard-page"><div className="mx-auto max-w-3xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">API keys</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Public API keys</h1>
      <p className="mt-2 text-sm leading-6 text-muted">
        Use <code className="font-mono">POST /api/v1/research</code> and{" "}
        <code className="font-mono">POST /api/v1/verify</code> with header{" "}
        <code className="font-mono">X-API-Key</code> (20 requests/hour/key).
        Keys are hashed at rest and shown <strong>once</strong>. Generated keys
        reset when the backend restarts — the durable option is the{" "}
        <code className="font-mono">QUADAGENT_API_KEY_HASHES</code> env var.
      </p>
      {err && <p className="mt-4 text-sm text-(--color-bad)">{err}</p>}
      <div className="mt-6 flex gap-2">
        <input value={label} onChange={(e) => setLabel(e.target.value)}
          placeholder="Key label (e.g. my-app)"
          className="console-panel min-w-0 flex-1 rounded-2xl px-4 py-3 outline-none" aria-label="Key label" />
        <button onClick={create} className="rounded-xl bg-accent px-5 py-3 text-sm font-extrabold text-bg">
          Generate key</button>
      </div>
      {fresh && (
        <div className="console-panel mt-4 rounded-2xl p-4">
          <p className="text-xs font-bold text-(--color-warn)">Copy now — shown only once:</p>
          <code className="mt-2 block break-all font-mono text-sm">{fresh}</code>
          <button className="mt-2 rounded-full border border-line px-3 py-1 text-xs font-semibold"
            onClick={() => navigator.clipboard.writeText(fresh)}>Copy key</button>
        </div>)}
      <div className="mt-6 space-y-3">
        {keys.length === 0 && <p className="text-sm text-muted">No keys yet.</p>}
        {keys.map((k) => (
          <div key={k.id} className="console-panel flex items-center justify-between rounded-2xl p-4">
            <div><p className="font-semibold">{k.label}</p>
              <p className="font-mono text-xs text-muted">qa_…{k.id} · {new Date(k.created_at).toLocaleString()}</p></div>
            <button onClick={() => revoke(k.id)}
              className="rounded-full border border-(--color-bad)/60 px-3 py-1.5 text-xs font-bold text-(--color-bad)">
              Revoke</button>
          </div>))}
      </div>
    </div></div>
  );
}
