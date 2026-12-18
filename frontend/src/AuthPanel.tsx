import { useEffect, useState } from "react";
import { authConfigured, loadSession, sendMagicLink, signInWithGoogle, signOut, myReports, type Session } from "./auth";

export function useSession() {
  const [session, setSession] = useState<Session | null>(null);
  useEffect(() => { setSession(loadSession()); }, []);
  return { session, setSession };
}

export default function AuthPanel({ session, setSession }: {
  session: Session | null; setSession: (s: Session | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [msg, setMsg] = useState("");
  const [reports, setReports] = useState<{ id: string; question: string; is_public: boolean }[]>([]);
  useEffect(() => {
    if (open && session) myReports(session.access_token)
      .then((d) => { setReports(d.reports); if (d.user.email) setMsg(d.user.email); })
      .catch(() => setMsg("Session expired — sign in again."));
  }, [open, session]);
  return (
    <div className="relative shrink-0">
      <button onClick={() => setOpen(!open)} aria-haspopup="dialog" aria-expanded={open}
        className="flex h-8 items-center rounded-full px-2 text-xs font-semibold whitespace-nowrap text-muted transition hover:bg-accent/12 hover:text-accent sm:px-3">
        {session ? (<><span className="hidden min-[480px]:inline">My reports</span><span className="min-[480px]:hidden">Reports</span></>) : "Sign in"}
      </button>
      {open && (<>
        <div className="fixed inset-0 z-40 bg-black/50 sm:hidden" onClick={() => setOpen(false)} aria-hidden />
        <div role="dialog" aria-label="Account" className="dashboard-dark console-panel dropdown-panel absolute top-[calc(100%+10px)] right-0 z-50 block max-h-[calc(100dvh-6rem)] w-[min(20rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl p-4 text-left shadow-xl">
          {!authConfigured && <span className="block text-xs leading-5 text-muted">
            Accounts setup pending — 2-minute guide in <span className="font-mono">docs/AUTH_SETUP.md</span>.
            Research, sharing and downloads work without an account.</span>}
          {authConfigured && !session && (<>
            <span className="mono-label block text-accent">Sign in</span>
            <button className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-bg/50 px-3 py-2 text-sm font-semibold transition hover:border-accent hover:text-accent"
              onClick={() => signInWithGoogle()}>
              <svg width="16" height="16" viewBox="0 0 48 48" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.1H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.3 6.1 29.3 4 24 4 13 4 4 13 4 24s9 20 20 20 20-9 20-20c0-1.3-.1-2.6-.4-3.9z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.3 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.1H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C36.9 39.2 44 34 44 24c0-1.3-.1-2.6-.4-3.9z"/></svg>
              Continue with Google</button>
            <span className="mt-3 flex items-center gap-2 text-[11px] text-muted">
              <span className="h-px flex-1 bg-line" />or email magic link — no password<span className="h-px flex-1 bg-line" /></span>
            <input value={email} onChange={(e) => setEmail(e.target.value)} type="email"
              placeholder="you@example.com" aria-label="Email"
              className="mt-3 w-full rounded-xl border border-line bg-bg/50 px-3 py-2 text-sm outline-none focus:border-accent" />
            <button className="mt-2 w-full rounded-xl bg-accent px-3 py-2 text-sm font-bold text-bg"
              onClick={async () => { try { await sendMagicLink(email); setMsg("Magic link sent — check your inbox."); }
                catch (e) { setMsg(String(e)); } }}>Email me a sign-in link</button>
          </>)}
          {session && (<>
            <span className="mono-label block text-accent">My reports</span>
            {msg && <span className="mt-1 block truncate text-xs text-muted">{msg}</span>}
            <span className="mt-2 block max-h-48 space-y-1 overflow-y-auto">
              {reports.length === 0 && <span className="block text-xs text-muted">No saved reports yet — share a report while signed in.</span>}
              {reports.map((r) => (
                <a key={r.id} href={`/r/${r.id}`} className="block truncate rounded-lg px-2 py-1.5 text-xs hover:bg-accent/10">
                  {r.is_public ? "🌐" : "🔒"} {r.question}</a>))}
            </span>
            <button className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-bg/40 px-3 py-2.5 text-sm font-semibold text-ink transition hover:border-bad/60 hover:text-bad"
              onClick={() => { signOut(); setSession(null); }}>Sign out</button>
          </>)}
          {msg && !session && <span className="mt-2 block text-xs text-muted">{msg}</span>}
          <button onClick={() => setOpen(false)} aria-label="Close account panel"
            className="mt-3 w-full rounded-xl border border-line px-3 py-2 text-sm font-semibold text-muted sm:hidden">Close</button>
        </div></>)}
    </div>
  );
}
