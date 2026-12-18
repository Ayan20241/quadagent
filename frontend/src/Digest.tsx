import { useEffect, useState } from "react";
import { ThemeToggle } from "./theme";
import { authHeaders, getFeatures, sendDigest } from "./api";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://localhost:8000";

interface Item {
  id: string; question: string; summary: string; last_checked: string | null;
  alert: boolean; claim_count: number; frequency: string; trust_claims: string[];
}

export default function Digest() {
  const [items, setItems] = useState<Item[]>([]);
  const [err, setErr] = useState("");
  const [mailMsg, setMailMsg] = useState("");
  const [emailOn, setEmailOn] = useState<boolean | null>(null);
  useEffect(() => { getFeatures().then((f) => setEmailOn(f.email_alerts)).catch(() => setEmailOn(null)); }, []);
  useEffect(() => {
    fetch(`${API}/digest`, { headers: authHeaders() }).then((r) => { if (r.status === 401) throw new Error("Sign in to see your digest — watch topics are private."); return r.json(); })
      .then((d) => setItems(d.items ?? []))
      .catch((e) => setErr(e instanceof Error && e.message.includes("Sign in") ? e.message : "Could not load digest — backend waking up, retry in a minute."));
  }, []);
  return (
    <div className="dashboard-dark dashboard-page"><div className="mx-auto max-w-4xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">Research digest</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Your scheduled research digest</h1>
      <p className="mt-2 text-sm text-muted">
        Latest verified answer per watch topic, kept fresh by its timer
        (daily/weekly). Changed claims are flagged.
      </p>
      {err && <p className="mt-4 text-sm text-(--color-bad)">{err}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button onClick={async () => { setMailMsg("Sending…"); try { const r = await sendDigest(); setMailMsg(r.sent ? "Digest emailed." : `Not sent — ${r.reason ?? "email not configured"}.`); } catch { setMailMsg("Send failed — backend waking up or cron secret set."); } }}
          className="rounded-full border border-line px-4 py-1.5 text-xs font-semibold text-muted transition hover:border-accent hover:text-accent">Email me this digest</button>
        <span className="text-xs text-muted">{emailOn ? "Email alerts ON" : "Email pending — free mail key not set (Status page)"}</span>
        {mailMsg && <span className="text-xs text-muted">{mailMsg}</span>}
      </div>
      {items.length === 0 && !err && (
        <p className="console-panel mt-6 rounded-2xl p-5 text-sm text-muted">
          No watch topics yet — add one from the bell on the home page and
          its verified answer will appear here after the first check.
        </p>)}
      <div className="mt-6 space-y-4">
        {items.map((i) => (
          <article key={i.id} className="console-panel rounded-2xl p-5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-semibold">{i.question}</h2>
              {i.alert && <span className="rounded-full bg-(--color-bad)/15 px-2 py-0.5 text-xs font-bold text-(--color-bad)">claims changed</span>}
              <span className="text-xs text-muted">{i.frequency} · {i.claim_count} verified claims
                {i.last_checked ? ` · checked ${new Date(i.last_checked).toLocaleString()}` : " · never checked"}</span>
            </div>
            <p className="mt-2 text-sm leading-6">{i.summary || "No answer yet — run Check now in the Watch panel."}</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">
              {i.trust_claims.map((c, k) => <li key={k}>{c}</li>)}
            </ul>
          </article>))}
      </div>
    </div></div>
  );
}
