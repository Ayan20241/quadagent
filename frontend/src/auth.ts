// Supabase Auth (Google OAuth + magic link) via REST — no SDK dependency.
// Activates when VITE_SUPABASE_URL + VITE_SUPABASE_ANON_KEY are set
// (publishable key, browser-safe). See docs/AUTH_SETUP.md.
const URL_ = import.meta.env.VITE_SUPABASE_URL as string | undefined;
const KEY = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;
export const authConfigured = Boolean(URL_ && KEY);
export interface Session { access_token: string; email: string; user_id: string }
export function loadSession(): Session | null {
  // Magic-link return: #access_token=... in URL hash
  const hash = new URLSearchParams(window.location.hash.slice(1));
  const token = hash.get("access_token");
  if (token) {
    const s: Session = { access_token: token, email: "", user_id: "" };
    localStorage.setItem("quadagent-session", JSON.stringify(s));
    window.history.replaceState(null, "", window.location.pathname);
    return s;
  }
  try { return JSON.parse(localStorage.getItem("quadagent-session") ?? "null"); }
  catch { return null; }
}
// Surface the server's exact error message (Supabase: msg / message /
// error_description; FastAPI: detail) instead of a generic status code,
// so the user sees the real cause (e.g. rate limit, invalid email).
async function errorMessage(r: Response, fallback: string): Promise<string> {
  try {
    const j = await r.json() as Record<string, unknown>;
    const msg = j.msg ?? j.message ?? j.error_description ?? j.error ?? j.detail;
    if (typeof msg === "string" && msg.trim()) return msg;
  } catch { /* non-JSON body */ }
  return `${fallback} (${r.status})`;
}
export async function sendMagicLink(email: string): Promise<void> {
  const r = await fetch(`${URL_}/auth/v1/otp`, { method: "POST",
    headers: { apikey: KEY!, "Content-Type": "application/json" },
    body: JSON.stringify({ email, create_user: true,
      options: { email_redirect_to: window.location.origin } }) });
  if (!r.ok) throw new Error(await errorMessage(r, "Sign-in email failed"));
}
export function signInWithGoogle(): void {
  // Supabase OAuth authorize endpoint; returns to this origin with
  // #access_token=... in the hash, which loadSession() already handles.
  // Needs the Google provider enabled in Supabase (docs/AUTH_SETUP.md).
  const redirect = encodeURIComponent(window.location.origin);
  window.location.href = `${URL_}/auth/v1/authorize?provider=google&redirect_to=${redirect}`;
}
export function signOut() { localStorage.removeItem("quadagent-session"); }
export async function myReports(token: string) {
  const base = (import.meta.env.VITE_API_BASE as string) ?? "http://localhost:8000";
  const r = await fetch(`${base}/my-reports`, { headers: { Authorization: `Bearer ${token}` } });
  if (!r.ok) throw new Error(await errorMessage(r, "My reports failed"));
  return r.json() as Promise<{ user: { email: string }; reports: { id: string; question: string; created_at: string; is_public: boolean }[] }>;
}
