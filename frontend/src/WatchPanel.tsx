import { useCallback, useEffect, useRef, useState } from "react";
import {
  addWatch, checkAllWatch, checkWatch, deleteWatch, listWatch,
  markWatchSeen, type WatchTopic,
} from "./api";

function timeAgo(iso: string | null): string {
  if (!iso) return "never checked";
  const mins = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000));
  if (mins < 1) return "checked just now";
  if (mins < 60) return `checked ${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `checked ${hours}h ago`;
  return `checked ${Math.round(hours / 24)}d ago`;
}

/** Header bell + watch-topics panel: auto-check diffs and alerts.
 *  A scheduler hits POST /watch/check-all (docs/AUTOMATION.md); this panel
 *  surfaces alerts, diffs, manual checks, add/delete. */
export default function WatchPanel({ demo, addRequest }: {
  demo: boolean;
  /** Incrementing signal from the report's "Watch this question" button. */
  addRequest: { question: string; nonce: number } | null;
}) {
  const [open, setOpen] = useState(false);
  const [topics, setTopics] = useState<WatchTopic[]>([]);
  const [alerts, setAlerts] = useState(0);
  const [persistent, setPersistent] = useState(true);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    try {
      const data = await listWatch();
      setTopics(data.topics);
      setAlerts(data.alerts);
      setPersistent(data.persistent);
    } catch {
      /* backend asleep/unreachable — badge stays as-is */
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    if (open) void refresh();
  }, [open, refresh]);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const add = useCallback(async (question: string) => {
    const q = question.trim();
    if (!q) return;
    setBusy("add"); setMsg("");
    try {
      await addWatch(q);
      setDraft("");
      await refresh();
      setMsg("Watching — first check sets the baseline, later changes alert you.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Could not add watch.");
    }
    setBusy("");
  }, [refresh]);

  useEffect(() => {
    if (addRequest?.nonce) {
      setOpen(true);
      void add(addRequest.question);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [addRequest?.nonce]);

  async function runCheck(id: string) {
    setBusy(id); setMsg("");
    try {
      const r = await checkWatch(id, demo);
      await refresh();
      setExpanded(id);
      setMsg(r.baseline
        ? "Baseline set — future checks diff against this."
        : r.changed
          ? `${r.added.length + r.removed.length} claim change(s) found.`
          : "No change since last check.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Check failed.");
    }
    setBusy("");
  }

  async function runCheckAll() {
    setBusy("all"); setMsg("");
    try {
      const r = await checkAllWatch(demo);
      await refresh();
      setMsg(`Checked ${r.checked} topic(s) — ${r.alerts} with changes.`);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Check-all failed.");
    }
    setBusy("");
  }

  return (
    <div ref={rootRef} className="relative shrink-0">
      <button
        onClick={() => setOpen(!open)}
        aria-haspopup="dialog" aria-expanded={open}
        aria-label={alerts ? `Watch topics — ${alerts} alert(s)` : "Watch topics"}
        title="Watch topics — auto-checks alert you when verified claims change"
        className="relative flex h-8 items-center gap-1.5 rounded-full px-2 text-xs font-semibold whitespace-nowrap text-muted transition hover:bg-accent/12 hover:text-accent sm:px-3"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
          strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden>
          <path d="M6 9a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6" />
          <path d="M10 20a2 2 0 0 0 4 0" />
        </svg>
        <span className="hidden min-[1100px]:inline">Watch</span>
        {alerts > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-(--color-bad) px-1 text-[0.6rem] font-bold text-white">
            {alerts}
          </span>
        )}
      </button>

      {open && (
        <div role="dialog" aria-label="Watch topics"
          className="console-panel dropdown-panel absolute top-[calc(100%+10px)] right-0 z-50 block max-h-[calc(100dvh-6rem)] w-[min(24rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl p-4 text-left shadow-xl">
          <span className="mono-label block text-accent">Watch topics</span>
          <p className="mt-1 text-xs leading-5 text-muted">
            Auto-checks re-run these questions on a schedule and alert you
            when verified claims change.
            {!persistent && " Storage is in-memory right now — topics reset when the backend restarts."}
          </p>

          {alerts > 0 && (
            <p className="mt-3 rounded-xl border border-(--color-bad)/50 bg-(--color-bad)/10 px-3 py-2 text-xs font-semibold text-ink">
              {alerts} topic(s) changed since last check — review the diff below.
            </p>
          )}

          <div className="mt-3 flex gap-2">
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") void add(draft); }}
              placeholder="Question to watch…"
              aria-label="Question to watch"
              className="min-w-0 flex-1 rounded-xl border border-line bg-bg/50 px-3 py-2 text-sm outline-none focus:border-accent"
            />
            <button
              onClick={() => void add(draft)}
              disabled={busy === "add" || !draft.trim()}
              className="shrink-0 rounded-xl bg-accent px-3 py-2 text-sm font-bold text-bg transition hover:opacity-90 disabled:opacity-50"
            >
              {busy === "add" ? "Adding…" : "Watch"}
            </button>
          </div>

          {topics.length > 0 && (
            <button
              onClick={() => void runCheckAll()}
              disabled={busy === "all"}
              className="mt-3 w-full rounded-xl border border-accent px-3 py-2 text-sm font-bold text-accent transition hover:bg-accent/15 disabled:opacity-50"
            >
              {busy === "all" ? "Checking all…" : `Check all now${demo ? " (sample data)" : ""}`}
            </button>
          )}

          {msg && <p className="mt-2 text-xs leading-5 text-muted">{msg}</p>}

          <div className="mt-3 space-y-2">
            {topics.length === 0 && (
              <p className="text-xs leading-5 text-muted">
                Nothing watched yet. Add a question above, or use
                “Watch this question” on any report.
              </p>
            )}
            {topics.map((t) => (
              <div key={t.id}
                className={`rounded-xl border px-3 py-2.5 ${t.alert ? "border-(--color-bad)/60" : "border-line"}`}>
                <p className="text-sm font-semibold text-ink">{t.question}</p>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                  <span>{timeAgo(t.last_checked)}</span>
                  {t.claim_count > 0 && <span>· {t.claim_count} verified claims</span>}
                  {t.alert && (
                    <span className="rounded-full bg-(--color-bad)/15 px-2 py-0.5 font-bold text-(--color-bad)">
                      {t.diff.changed_count} claim{t.diff.changed_count === 1 ? "" : "s"} changed
                    </span>
                  )}
                  {!t.alert && t.last_checked && !t.diff.baseline && t.diff.changed_count === 0 && (
                    <span className="rounded-full bg-accent/12 px-2 py-0.5 font-semibold text-accent">no change</span>
                  )}
                  {t.diff.baseline && t.last_checked && (
                    <span className="rounded-full bg-accent/12 px-2 py-0.5 font-semibold text-accent">baseline set</span>
                  )}
                </p>

                {expanded === t.id && (t.diff.added.length > 0 || t.diff.removed.length > 0) && (
                  <div className="mt-2 space-y-1.5 text-xs leading-5">
                    {t.diff.added.map((c) => (
                      <p key={`a-${c}`} className="rounded-lg bg-accent/10 px-2 py-1.5 text-ink">
                        <span className="font-bold text-accent">+ New:</span> {c}
                      </p>
                    ))}
                    {t.diff.removed.map((c) => (
                      <p key={`r-${c}`} className="rounded-lg bg-(--color-bad)/10 px-2 py-1.5 text-ink">
                        <span className="font-bold text-(--color-bad)">− Gone:</span> {c}
                      </p>
                    ))}
                  </div>
                )}

                <div className="mt-2 flex flex-wrap gap-1.5">
                  <button
                    onClick={() => void runCheck(t.id)}
                    disabled={busy === t.id}
                    className="rounded-full border border-line px-2.5 py-1 text-xs font-semibold text-muted transition hover:border-accent hover:text-accent disabled:opacity-50"
                  >
                    {busy === t.id ? "Checking…" : "Check now"}
                  </button>
                  {(t.diff.added.length > 0 || t.diff.removed.length > 0) && (
                    <button
                      onClick={() => setExpanded(expanded === t.id ? null : t.id)}
                      className="rounded-full border border-line px-2.5 py-1 text-xs font-semibold text-muted transition hover:border-accent hover:text-accent"
                    >
                      {expanded === t.id ? "Hide diff" : "View diff"}
                    </button>
                  )}
                  {t.alert && (
                    <button
                      onClick={async () => { await markWatchSeen(t.id); await refresh(); }}
                      className="rounded-full border border-accent px-2.5 py-1 text-xs font-bold text-accent transition hover:bg-accent/15"
                    >
                      Mark seen
                    </button>
                  )}
                  <button
                    onClick={async () => { await deleteWatch(t.id); await refresh(); }}
                    className="rounded-full border border-line px-2.5 py-1 text-xs font-semibold text-muted transition hover:border-(--color-bad) hover:text-(--color-bad)"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
