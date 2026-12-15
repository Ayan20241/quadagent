import { useEffect, useState } from "react";
import { authConfigured, loadSession, sendMagicLink, signOut, myReports, type Session } from "./auth";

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
    <span className="relative">
      <button onClick={() => setOpen(!open)} aria-haspopup="dialog" aria-expanded={open}
        className="flex h-8 items-center rounded-full px-3 text-xs font-semibold text-muted transition hover:bg-accent/12 hover:text-accent">
        {session ? "My reports" : "Sign in"}
      </button>
      {open && (
        <span role="dialog" aria-label="Account" className="console-panel absolute right-0 top-10 z-40 block w-72 rounded-2xl p-4 text-left shadow-xl">
          {!authConfigured && <span className="block text-xs leading-5 text-muted">
            Accounts setup pending — 2-minute guide in <span className="font-mono">docs/AUTH_SETUP.md</span>.
            Research, sharing and downloads work without an account.</span>}
          {authConfigured && !session && (<>
            <span className="mono-label block text-accent">Sign in</span>
            <span className="mt-1 block text-xs text-muted">Email magic link — no password.</span>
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
            <button className="mt-3 text-xs font-semibold text-muted hover:text-accent"
              onClick={() => { signOut(); setSession(null); }}>Sign out</button>
          </>)}
          {msg && !session && <span className="mt-2 block text-xs text-muted">{msg}</span>}
        </span>)}
    </span>
  );
}
