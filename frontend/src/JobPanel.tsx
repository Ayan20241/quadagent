import { useEffect, useRef, useState } from "react";
import { createJob, jobStatus, cancelJob, type JobState, type ResearchResult } from "./api";

export default function JobPanel({ question, demo, onDone }: {
  question: string; demo: boolean; onDone: (r: ResearchResult) => void;
}) {
  const [job, setJob] = useState<JobState | null>(null);
  const [err, setErr] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearInterval(timer.current), []);
  async function start() {
    if (!question.trim()) { setErr("Type a question first."); return; }
    setErr("");
    try {
      const id = await createJob(question.trim(), demo);
      setJob({ id, status: "queued", progress: [], result: null, error: "", attempts: 0 });
      timer.current = window.setInterval(async () => {
        try {
          const j = await jobStatus(id); setJob(j);
          if (["done", "error", "cancelled"].includes(j.status)) {
            window.clearInterval(timer.current);
            if (j.status === "done" && j.result) onDone(j.result);
          }
        } catch { window.clearInterval(timer.current); }
      }, 2000);
    } catch (e) { setErr(String(e)); }
  }
  const active = job && ["queued", "running"].includes(job.status);
  return (
    <div className="mt-3 text-center">
      {!active && (
        <button onClick={start} className="text-xs font-semibold text-muted underline-offset-4 transition hover:text-accent hover:underline">
          Run in background (job queue) — keep browsing, report lands when ready
        </button>)}
      {err && <p className="mt-1 text-xs text-bad">{err}</p>}
      {job && (
        <div className="console-panel mx-auto mt-3 max-w-xl rounded-2xl p-4 text-left">
          <div className="flex items-center justify-between gap-3">
            <span className="mono-label text-accent">Background job · {job.status}</span>
            {active && <button onClick={() => cancelJob(job.id)}
              className="rounded-full border border-bad/50 px-3 py-1 text-xs font-semibold text-bad hover:bg-bad/10">Cancel</button>}
          </div>
          <div className="terminal mt-3 max-h-32 overflow-y-auto rounded-xl px-3 py-2 font-mono text-[0.7rem] leading-5">
            {job.progress.length ? job.progress.map((l, i) => <div key={i}>&gt; {l}</div>)
              : <div>&gt; queued — worker will pick this up…</div>}
            {job.error && <div className="text-bad">&gt; {job.error}</div>}
          </div>
        </div>)}
    </div>
  );
}
