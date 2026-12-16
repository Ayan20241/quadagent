import { ThemeToggle } from "./theme";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "https://quadagent-api.onrender.com";
const ROWS: [string, string, string][] = [
  ["POST", "/api/v1/research", "Full verified research report (API key required)"],
  ["POST", "/api/v1/verify", "Verify one claim (API key required)"],
  ["POST", "/verify", "Verify one claim (rate-limited, no key)"],
  ["POST", "/research/stream", "Streaming research with per-agent events (SSE)"],
  ["POST", "/compare", "Two topics side-by-side verified"],
  ["GET", "/gallery", "Public gallery reports"],
  ["GET", "/health · /features · /metrics", "Status, feature flags, operational metrics"],
];

export default function ApiDocs() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">API docs</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">QuadAgent API</h1>
      <p className="mt-2 text-sm text-muted">Base URL <code className="text-accent">{API}</code>. Get a key at <a href="/api-keys" className="text-accent hover:underline">/api-keys</a> (sign in first). Rate limit: 20 requests/hour/key. Every claim returned is critic-verified with citations.</p>
      <div className="console-panel mt-6 overflow-x-auto rounded-2xl p-5">
        <pre className="text-xs leading-5">{`curl -X POST ${API}/api/v1/verify \\
  -H "X-API-Key: YOUR_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"statement": "UPI is accepted in 7 countries"}'`}</pre>
      </div>
      <div className="mt-4 space-y-2">
        {ROWS.map(([m, p, d]) => (
          <div key={p} className="console-panel flex flex-wrap items-center gap-3 rounded-2xl px-5 py-3 text-sm">
            <span className="mono-label text-accent">{m}</span><code>{p}</code>
            <span className="text-xs text-muted">{d}</span>
          </div>))}
      </div>
      <p className="mt-6 text-xs text-muted">Embed a verifier on your site: <a href="/embed" className="text-accent hover:underline">/embed</a> · Browser extension: <a href="/extension" className="text-accent hover:underline">/extension</a></p>
    </div>
  );
}
