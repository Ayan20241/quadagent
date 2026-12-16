export interface Source {
  id: string;
  title: string;
  url: string;
  content: string;
  sub_question: string;
  quality_score?: number;
  quality_label?: string;
  quality_kind?: string;
  relevance_score?: number;
  semantic_score?: number;
  source_type?: string;
}

export interface Claim {
  text: string;
  source_id: string;
  quote: string;
  citation_valid: boolean;
  drop_reason: string;
  verdict: string;
  verdict_reason: string;
  panel_votes?: { model: string; verdict: string; reason: string }[];
  confidence?: number;
  round: number;
}

export interface Verification {
  claims_checked: number;
  supported: number;
  unsupported: number;
  contradicted: number;
  needs_more_evidence: number;
  dropped: number;
  revision_rounds: number;
}

export interface ResearchResult {
  question: string;
  sub_questions: string[];
  sources: Source[];
  claims: Claim[];
  dropped_claims: Claim[];
  verification: Verification;
  stats?: { seconds: number; llm_calls: number; searches: number; models_used: string[] };
  summary?: string;
  log: string[];
  mode: string;
  cached?: boolean;
}

export type StreamEvent =
  | { type: "log"; node: string; lines: string[] }
  | { type: "claims"; node: string; claims: Claim[] }
  | { type: "result"; result: ResearchResult }
  | { type: "error"; message: string };

const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  "http://localhost:8000";

/** Bearer header for private endpoints (watch/upload/translate/share/
 * digest/jobs/metrics). Session lives in localStorage (auth.ts). */
export function authHeaders(): Record<string, string> {
  try {
    const s = JSON.parse(localStorage.getItem("quadagent-session") ?? "null");
    return s?.access_token ? { Authorization: `Bearer ${s.access_token}` } : {};
  } catch { return {}; }
}

async function detailError(resp: Response, fallback: string): Promise<Error> {
  const data = await resp.json().catch(() => ({}));
  if (resp.status === 401) return new Error("Sign in required for this feature.");
  return new Error(data.detail ?? `${fallback} (${resp.status})`);
}

export interface DocumentInput {
  text: string;
  title: string;
  url: string;
  webSearch: boolean;
}

export async function uploadDocument(
  file: File,
): Promise<{ title: string; text: string }> {
  const form = new FormData();
  form.append("file", file);
  const resp = await fetch(`${API_BASE}/upload`, { method: "POST", body: form, headers: authHeaders() });
  if (!resp.ok) throw await detailError(resp, "Upload failed");
  return resp.json();
}

export async function streamResearch(
  question: string,
  demo: boolean,
  onEvent: (event: StreamEvent) => void,
  doc?: DocumentInput,
  opts?: { deep?: boolean; template?: string; documents?: { text: string; title: string }[] },
): Promise<void> {
  const resp = await fetch(`${API_BASE}/research/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      demo,
      document_text: doc?.text ?? "",
      document_title: doc?.title ?? "Uploaded document",
      document_url: doc?.url ?? "",
      web_search: doc?.webSearch ?? true,
      deep: opts?.deep ?? false,
      template: opts?.template ?? "standard",
      documents: opts?.documents ?? [],
    }),
  });
  if (!resp.ok || !resp.body) {
    throw new Error(`Backend returned ${resp.status}`);
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";
    for (const chunk of chunks) {
      const line = chunk.trim();
      if (line.startsWith("data:")) {
        onEvent(JSON.parse(line.slice(5)) as StreamEvent);
      }
    }
  }
}

export interface FollowupAnswer {
  covered: boolean;
  answer: string;
  cited_claims: number[];
}

export async function followUp(
  question: string,
  result: ResearchResult,
  demo: boolean,
): Promise<FollowupAnswer> {
  const resp = await fetch(`${API_BASE}/followup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      claims: result.claims,
      sources: result.sources,
      demo,
    }),
  });
  if (!resp.ok) throw new Error(`Backend returned ${resp.status}`);
  return (await resp.json()) as FollowupAnswer;
}

export async function translateClaims(
  texts: string[],
  demo: boolean,
  target = "Hindi",
): Promise<string[]> {
  const resp = await fetch(`${API_BASE}/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ texts, target, demo }),
  });
  if (!resp.ok) throw await detailError(resp, "Translate failed");
  const data = (await resp.json()) as { translations: string[] };
  return data.translations;
}

export function reportMarkdown(result: ResearchResult): string {
  const v = result.verification;
  const lines = [
    `# QuadAgent Verified Report`,
    ``,
    `**Question:** ${result.question}`,
    ``,
    `> ${v.claims_checked} claims checked · ${v.supported} supported · ${v.unsupported} unsupported · ${v.contradicted} contradicted · ${v.dropped} dropped · ${v.revision_rounds} revision rounds`,
    ``,
  ];
  if (result.summary) lines.push(result.summary, ``);
  lines.push(`## Verified claims`, ``);
  result.claims.forEach((c, i) => {
    lines.push(
      `${i + 1}. ${c.text} [${c.source_id}]` +
        (c.confidence ? ` — ${c.confidence}% confidence` : ""),
      `   > "${c.quote}"`,
      ``,
    );
  });
  if (result.dropped_claims.length) {
    lines.push(`## Dropped claims (disclosed)`, ``);
    result.dropped_claims.forEach((c) =>
      lines.push(`- ~~${c.text}~~ — ${c.drop_reason}`),
    );
    lines.push(``);
  }
  lines.push(`## Sources`, ``);
  result.sources.forEach((s) =>
    lines.push(`- [${s.id}] [${s.title}](${s.url})`),
  );
  lines.push(``, `---`, `Generated by QuadAgent — no claim ships unverified.`);
  return lines.join("\n");
}


export interface VerifyResult {
  statement: string;
  verdict: string;
  reason: string;
  panel_votes?: { model: string; verdict: string; reason: string }[];
  sources: { id: string; title: string; url: string; quality_score?: number; quality_label?: string }[];
}

export async function verifyClaim(
  statement: string,
  demo: boolean,
): Promise<VerifyResult> {
  const resp = await fetch(`${API_BASE}/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ statement, demo }),
  });
  if (!resp.ok) throw new Error(`Backend returned ${resp.status}`);
  return resp.json();
}


export async function persistenceEnabled(): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE}/features`);
    if (!resp.ok) return false;
    const data = await resp.json();
    return Boolean(data.shareable_links);
  } catch {
    return false;
  }
}

export async function shareReport(result: ResearchResult, isPublic = false, token?: string, gallery = false): Promise<string> {
  const resp = await fetch(`${API_BASE}/share`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : authHeaders()) },
    body: JSON.stringify({ result, is_public: isPublic, gallery }),
  });
  if (!resp.ok) throw await detailError(resp, "Share failed");
  const data = await resp.json();
  return `${window.location.origin}${data.path}`;
}

export async function loadSharedReport(id: string): Promise<ResearchResult> {
  const resp = await fetch(`${API_BASE}/shared/${id}`, { headers: authHeaders() });
  if (!resp.ok) throw new Error(`Report not found (${resp.status})`);
  const row = await resp.json();
  return row.payload as ResearchResult;
}

export interface JobState { id: string; status: string; progress: string[]; result: ResearchResult | null; error: string; attempts: number }
export async function createJob(question: string, demo: boolean): Promise<string> {
  const r = await fetch(`${API_BASE}/jobs`, { method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ question, demo }) });
  if (!r.ok) throw new Error(`Queue failed (${r.status})`);
  return (await r.json()).job_id;
}
export async function jobStatus(id: string): Promise<JobState> {
  const r = await fetch(`${API_BASE}/jobs/${id}`, { headers: authHeaders() });
  if (!r.ok) throw new Error(`Job lookup failed (${r.status})`);
  return r.json();
}
export async function cancelJob(id: string): Promise<void> {
  await fetch(`${API_BASE}/jobs/${id}`, { method: "DELETE", headers: authHeaders() });
}

export interface WatchDiff {
  added: string[];
  removed: string[];
  changed_count: number;
  baseline: boolean;
}

export interface WatchTopic {
  id: string;
  question: string;
  created_at: string | null;
  last_checked: string | null;
  alert: boolean;
  seen: boolean;
  diff: WatchDiff;
  claims: string[];
  claim_count: number;
  interval_hours: number;
  frequency: string;
  next_check_at: string | null;
  due: boolean;
}

export const WATCH_FREQUENCIES = [
  { hours: 6, label: "Every 6 hours" },
  { hours: 24, label: "Daily" },
  { hours: 48, label: "Every 2 days" },
  { hours: 168, label: "Weekly" },
];

async function watchFetch(path: string, init?: RequestInit) {
  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(init?.headers as Record<string, string> | undefined), ...authHeaders() },
  });
  if (!resp.ok) {
    const data = await resp.json().catch(() => ({}));
    throw new Error(data.detail ?? `Watch request failed (${resp.status})`);
  }
  return resp.json();
}

export async function listWatch(): Promise<{ topics: WatchTopic[]; alerts: number; persistent: boolean }> {
  return watchFetch("/watch");
}

export async function addWatch(question: string, intervalHours = 24): Promise<WatchTopic> {
  const data = await watchFetch("/watch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, interval_hours: intervalHours }),
  });
  return data.topic as WatchTopic;
}

export async function checkWatch(id: string, demo: boolean): Promise<{ changed: boolean; baseline: boolean; alert: boolean; added: string[]; removed: string[] }> {
  return watchFetch(`/watch/${id}/check?demo=${demo}`, { method: "POST" });
}

export async function checkAllWatch(demo: boolean): Promise<{ checked: number; alerts: number; skipped_not_due: number }> {
  return watchFetch(`/watch/check-all?demo=${demo}`, { method: "POST" });
}

export async function markWatchSeen(id: string): Promise<void> {
  await watchFetch(`/watch/${id}/seen`, { method: "POST" });
}

export async function setWatchTimer(id: string, intervalHours: number): Promise<void> {
  await watchFetch(`/watch/${id}/timer`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ interval_hours: intervalHours }),
  });
}

export async function getWatchReport(id: string): Promise<{ topic: WatchTopic; report: ResearchResult }> {
  return watchFetch(`/watch/${id}/report`);
}

export async function deleteWatch(id: string): Promise<void> {
  await watchFetch(`/watch/${id}`, { method: "DELETE" });
}

export interface Health { status: string; live_ready: boolean; persistence: boolean }
export interface Features { shareable_links: boolean; watch_topics: boolean; pgvector: boolean; embeddings: string; accounts: boolean; email_alerts: boolean; redis_cache: boolean }
export async function getHealth(): Promise<Health> {
  const r = await fetch(`${API_BASE}/health`); if (!r.ok) throw new Error(String(r.status)); return r.json();
}
export async function getFeatures(): Promise<Features> {
  const r = await fetch(`${API_BASE}/features`); if (!r.ok) throw new Error(String(r.status)); return r.json();
}
export async function sendDigest(): Promise<{ sent: boolean; reason?: string }> {
  const r = await fetch(`${API_BASE}/digest/send`, { method: "POST", headers: authHeaders() });
  if (!r.ok) throw new Error(`Digest send failed (${r.status})`); return r.json();
}
