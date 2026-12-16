import { useEffect, useState } from "react";
import { ThemeToggle } from "./theme";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://localhost:8000";

interface Item { id: string; question: string; summary: string; claims: number; created_at: string }

export default function Gallery() {
  const [items, setItems] = useState<Item[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    fetch(`${API}/gallery`).then((r) => r.json())
      .then((d) => setItems(d.items ?? []))
      .catch(() => setErr("Could not load gallery — backend waking up, retry in a minute."));
  }, []);
  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">Public gallery</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Verified reports gallery</h1>
      <p className="mt-2 text-sm text-muted">
        Reports their authors chose to publish. Every claim survived the critic.
        Publish yours: run research → Share → tick “Publish to gallery”.
      </p>
      {err && <p className="mt-4 text-sm text-(--color-bad)">{err}</p>}
      {items.length === 0 && !err && (
        <p className="console-panel mt-6 rounded-2xl p-5 text-sm text-muted">
          Nothing published yet — be the first.
        </p>)}
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        {items.map((i) => (
          <a key={i.id} href={`/r/${i.id}`}
            className="console-panel block rounded-2xl p-5 transition hover:-translate-y-0.5">
            <h2 className="font-serif text-lg leading-snug">{i.question}</h2>
            <p className="mt-2 line-clamp-3 text-sm leading-6 text-muted">{i.summary}</p>
            <p className="mt-3 font-mono text-xs text-accent">
              {i.claims} verified claims{i.created_at ? ` · ${new Date(i.created_at).toLocaleDateString()}` : ""}
            </p>
          </a>))}
      </div>
    </div>
  );
}
