import { useState } from "react";
import type { ResearchResult } from "./api";

/** Citation graph: claims (left) ↔ sources (right), pure SVG.
 * Line = claim cites source; dropped claims shown faded with ✗. */
export function CitationGraph({ result }: { result: ResearchResult }) {
  const [open, setOpen] = useState(false);
  const claims = [...result.claims.map((c) => ({ ...c, dropped: false })),
                  ...result.dropped_claims.map((c) => ({ ...c, dropped: true }))];
  const sources = result.sources;
  if (!claims.length || !sources.length) return null;
  const rowH = 34, h = Math.max(claims.length, sources.length) * rowH + 16;
  const y = (i: number, n: number) => 12 + (i + 0.5) * ((h - 24) / Math.max(n, 1));
  const srcIndex = new Map(sources.map((s, i) => [s.id, i]));
  return (
    <div className="console-panel mt-6 rounded-2xl p-5">
      <button onClick={() => setOpen(!open)} aria-expanded={open}
        className="flex w-full items-center justify-between text-left">
        <span className="mono-label text-accent">Citation graph — claims ↔ sources</span>
        <span className="text-xs font-bold text-muted">{open ? "▾ hide" : "▸ show"}</span>
      </button>
      {open && (
        <div className="mt-4 overflow-x-auto">
          <svg viewBox={`0 0 720 ${h}`} className="min-w-[560px] w-full" role="img"
            aria-label={`${claims.length} claims citing ${sources.length} sources`}>
            {claims.map((c, i) => {
              const si = srcIndex.get(c.source_id);
              if (si === undefined) return null;
              return <line key={`l${i}`} x1={250} y1={y(i, claims.length)}
                x2={470} y2={y(si, sources.length)}
                stroke="var(--color-accent)" strokeOpacity={c.dropped ? 0.15 : 0.55}
                strokeDasharray={c.dropped ? "4 4" : undefined} strokeWidth={1.4} />;
            })}
            {claims.map((c, i) => (
              <g key={`c${i}`} opacity={c.dropped ? 0.45 : 1}>
                <circle cx={250} cy={y(i, claims.length)} r={5}
                  fill={c.dropped ? "var(--color-bad)" : "var(--color-good)"} />
                <text x={240} y={y(i, claims.length) + 4} textAnchor="end"
                  fontSize={11} fill="var(--color-ink)">
                  {c.dropped ? "✗ " : ""}C{i + 1} {c.text.slice(0, 34)}…
                </text>
              </g>))}
            {sources.map((s, i) => (
              <g key={`s${i}`}>
                <circle cx={470} cy={y(i, sources.length)} r={5} fill="var(--color-accent)" />
                <text x={482} y={y(i, sources.length) + 4} fontSize={11} fill="var(--color-ink)">
                  {s.id} {s.title.slice(0, 36)}
                </text>
              </g>))}
          </svg>
          <p className="mt-2 text-xs text-muted">Solid line = verified claim cites source · dashed/faded = dropped claim.</p>
        </div>)}
    </div>
  );
}

/** Voice ask (Web Speech recognition) — browser-native, free. */
export function VoiceButton({ onText }: { onText: (t: string) => void }) {
  const [state, setState] = useState<"idle" | "listening" | "unsupported">("idle");
  function start() {
    const Rec = (window as unknown as { SpeechRecognition?: unknown; webkitSpeechRecognition?: unknown });
    const Ctor = (Rec.SpeechRecognition ?? Rec.webkitSpeechRecognition) as
      (new () => { lang: string; onresult: (e: { results: { [k: number]: { [k: number]: { transcript: string } } } }) => void;
                   onend: () => void; onerror: () => void; start: () => void }) | undefined;
    if (!Ctor) { setState("unsupported"); return; }
    const rec = new Ctor();
    rec.lang = "en-IN";
    setState("listening");
    rec.onresult = (e) => onText(e.results[0][0].transcript);
    rec.onend = () => setState("idle");
    rec.onerror = () => setState("idle");
    rec.start();
  }
  return (
    <button onClick={start} title="Ask by voice (browser speech recognition)"
      aria-label="Ask by voice"
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-muted transition hover:bg-accent/15 hover:text-accent">
      <svg viewBox="0 0 24 24" className={`h-5 w-5 ${state === "listening" ? "animate-pulse text-(--color-bad)" : ""}`}
        fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
        <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
      </svg>
      {state === "unsupported" && <span className="sr-only">Voice not supported in this browser</span>}
    </button>
  );
}

/** Read report aloud (speechSynthesis) with stop. */
export function ReadAloud({ result }: { result: ResearchResult }) {
  const [speaking, setSpeaking] = useState(false);
  if (!("speechSynthesis" in window)) return null;
  function toggle() {
    if (speaking) { window.speechSynthesis.cancel(); setSpeaking(false); return; }
    const text = `${result.question}. ${result.summary} ` +
      result.claims.map((c, i) => `Claim ${i + 1}: ${c.text}`).join(" ");
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-IN"; u.rate = 1.02;
    u.onend = () => setSpeaking(false);
    window.speechSynthesis.speak(u);
    setSpeaking(true);
  }
  return (
    <button onClick={toggle}
      className="no-print rounded-full border border-line px-4 py-2 text-xs font-bold transition hover:border-accent hover:text-accent">
      {speaking ? "■ Stop reading" : "▶ Read report aloud"}
    </button>
  );
}
