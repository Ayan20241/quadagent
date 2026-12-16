import { useEffect, useRef, useState } from "react";
import { ThemeToggle } from "./theme";
import AuthPanel, { useSession } from "./AuthPanel";
import WatchPanel from "./WatchPanel";
import JobPanel from "./JobPanel";
import { CitationGraph, VoiceButton, ReadAloud } from "./Extras";
import {
  followUp,
  loadSharedReport,
  persistenceEnabled,
  shareReport,
  uploadDocument,
  translateClaims,
  verifyClaim,
  type VerifyResult,
  streamResearch,
  type Claim,
  type ResearchResult,
  type Source,
} from "./api";

const AGENTS = [
  { node: "planner", name: "Planner", role: "Breaks the question down", icon: "M4 6h16M4 12h10M4 18h13" },
  { node: "retriever", name: "Retriever", role: "Collects live sources", icon: "M21 21l-4.3-4.3M11 19a8 8 0 1 1 0-16 8 8 0 0 1 0 16z" },
  { node: "writer", name: "Writer", role: "Drafts cited claims", icon: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" },
  { node: "critic", name: "Critic", role: "Tries to disprove every claim", icon: "M12 3l7 3v5c0 5-3.5 8.5-7 10-3.5-1.5-7-5-7-10V6l7-3zM9 12l2 2 4-4" },
] as const;

const EXAMPLES = [
  "What is the current market share of UPI in India?",
  "How effective are heat pumps in cold climates?",
  "What caused the 2024 global IT outage?",
];

type Phase = "ask" | "running" | "done";

interface HistoryItem {
  question: string;
  at: string;
  result: ResearchResult;
}

function loadHistory(): HistoryItem[] {
  try {
    return JSON.parse(localStorage.getItem("quadagent-history") ?? "[]");
  } catch {
    return [];
  }
}

function AgentIcon({ d, className }: { d: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" className={className ?? "h-5 w-5"} aria-hidden>
      <path d={d} />
    </svg>
  );
}

function CountUp({ value, suffix = "" }: { value: number; suffix?: string }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / 1100);
      setShown(Math.round(value * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <>{shown}{suffix}</>;
}

function TrustRing({ score }: { score: number }) {
  const r = 34;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative h-24 w-24 shrink-0" role="img" aria-label={`Trust score ${score} out of 100`}>
      <svg viewBox="0 0 84 84" className="h-full w-full -rotate-90">
        <circle cx="42" cy="42" r={r} fill="none" stroke="var(--color-line)" strokeOpacity="0.45" strokeWidth="7" />
        <circle
          cx="42" cy="42" r={r} fill="none"
          stroke="var(--color-accent)" strokeWidth="7" strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - score / 100)}
          className="ring-anim"
          style={{ ["--ring-c" as string]: c, filter: "drop-shadow(0 0 6px rgba(94,205,200,.55))" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="font-display text-[1.7rem] leading-none font-bold">
            <CountUp value={score} />
          </p>
          <p className="mono-label mt-1 text-[0.52rem] text-muted">Trust</p>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [question, setQuestion] = useState("");
  const [demo, setDemo] = useState(false);
  const [deep, setDeep] = useState(false);
  const [template, setTemplate] = useState("standard");
  const [watchAdd, setWatchAdd] = useState<{ question: string; nonce: number } | null>(null);
  const [phase, setPhase] = useState<Phase>("ask");
  const [activeNode, setActiveNode] = useState<string>("");
  const [doneNodes, setDoneNodes] = useState<Set<string>>(new Set());
  const [log, setLog] = useState<string[]>([]);
  const [draftClaims, setDraftClaims] = useState<Claim[]>([]);
  const [sourceFilter, setSourceFilter] = useState("all");
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Claim | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>(loadHistory);
  const [chat, setChat] = useState<{ q: string; a: string; covered: boolean }[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatPending, setChatPending] = useState("");
  const [hindi, setHindi] = useState<string[] | null>(null);
  const [hindiBusy, setHindiBusy] = useState(false);
  const [lang, setLang] = useState("Hindi");
  const [docOpen, setDocOpen] = useState(true);
  const [docUrl, setDocUrl] = useState("");
  const [docText, setDocText] = useState("");
  const [docTitle, setDocTitle] = useState("");
  const [extraDocs, setExtraDocs] = useState<{ text: string; title: string }[]>([]);
  const [docWeb, setDocWeb] = useState(true);
  const [docMsg, setDocMsg] = useState("");
  const [dragging, setDragging] = useState(false);
  const [replayIdx, setReplayIdx] = useState<number | null>(null);
  const [navActive, setNavActive] = useState<string>("");

  async function attachFile(f: File) {
    if (!/\.(pdf|txt|md|png|jpe?g|webp)$/i.test(f.name)) {
      setDocOpen(true);
      setDocMsg("Only PDF, .txt, .md, or image (PNG/JPG/WebP) files can be attached.");
      return;
    }
    if (/\.(png|jpe?g|webp)$/i.test(f.name)) {
      // Image/chart claim extraction: free client-side OCR (tesseract.js
      // loaded on demand from CDN — no bundle cost, no server, no key).
      setDocOpen(true);
      setDocMsg("Reading image text (OCR)… first run downloads the OCR engine.");
      try {
        const url = URL.createObjectURL(f);
        // @ts-expect-error CDN module, no types
        const Tesseract = (await import(/* @vite-ignore */ "https://cdn.jsdelivr.net/npm/tesseract.js@5/dist/tesseract.esm.min.js")).default;
        const { data } = await Tesseract.recognize(url, "eng");
        URL.revokeObjectURL(url);
        const text = (data.text ?? "").trim();
        if (!text) { setDocMsg("No readable text found in that image."); return; }
        if (!docText) { setDocText(text); setDocTitle(f.name); }
        else setExtraDocs((prev) => [...prev.slice(-4), { text, title: f.name }]);
        setDocMsg(`Attached image text: ${f.name} (${text.length.toLocaleString()} chars via OCR) — claims will be extracted and verified.`);
      } catch {
        setDocMsg("OCR failed — check connection and try again, or paste the text instead.");
      }
      return;
    }
    setDocOpen(true);
    setDocMsg("Reading file…");
    try {
      const up = await uploadDocument(f);
      if (!docText) { setDocText(up.text); setDocTitle(up.title); }
      else setExtraDocs((prev) => [...prev.slice(-4), { text: up.text, title: up.title }]);
      setDocMsg(`Attached: ${up.title} (${up.text.length.toLocaleString()} chars) — attach more PDFs to cross-check between documents.`);
    } catch (err) {
      setDocMsg(err instanceof Error ? err.message : "Upload failed.");
    }
  }
  const [canShare, setCanShare] = useState(false);
  const { session, setSession } = useSession();
  const [sharePublic, setSharePublic] = useState(false); // private by default
  const [shareGallery, setShareGallery] = useState(false);
  const [shareMsg, setShareMsg] = useState("");
  const [dlBusy, setDlBusy] = useState("");
  const [dlMsg, setDlMsg] = useState("");
  const [dlOpen, setDlOpen] = useState(false);
  const dlRef = useRef<HTMLDivElement>(null);
  const [verifyState, setVerifyState] = useState<
    { statement: string; busy: boolean; result?: VerifyResult; error?: string } | null
  >(null);
  const logRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const chatInputRef = useRef<HTMLInputElement>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const chatOpenerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [log, replayIdx]);

  // Follow-up window: Esc closes, body scroll locks, input takes focus,
  // and focus returns to the button that opened it.
  useEffect(() => {
    if (!chatOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setChatOpen(false);
    };
    window.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const t = setTimeout(() => chatInputRef.current?.focus(), 60);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
      clearTimeout(t);
      chatOpenerRef.current?.focus();
    };
  }, [chatOpen]);

  useEffect(() => {
    chatScrollRef.current?.scrollTo({ top: chatScrollRef.current.scrollHeight, behavior: "smooth" });
  }, [chat, chatBusy, chatOpen]);

  // Verification replay: re-play a finished session's log step by step.
  useEffect(() => {
    if (replayIdx === null || !result) return;
    if (replayIdx >= result.log.length) {
      const t = setTimeout(() => setReplayIdx(null), 900);
      return () => clearTimeout(t);
    }
    const t = setTimeout(() => setReplayIdx(replayIdx + 1), 620);
    return () => clearTimeout(t);
  }, [replayIdx, result]);

  const replaying = replayIdx !== null && !!result;
  const shownLog = replaying ? result!.log.slice(0, replayIdx) : log;
  const replayNode = (() => {
    if (!replaying || replayIdx === 0) return "";
    const line = result!.log[Math.min(replayIdx, result!.log.length) - 1] ?? "";
    if (line.startsWith("Planner")) return "planner";
    if (line.startsWith("Retriever")) return "retriever";
    if (line.startsWith("Writer")) return "writer";
    if (line.startsWith("Critic") || line.includes("✗")) return "critic";
    return "";
  })();

  useEffect(() => {
    if (!dlOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (!dlRef.current?.contains(e.target as Node)) setDlOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDlOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      window.removeEventListener("keydown", onKey);
    };
  }, [dlOpen]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "/" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    const hash = window.location.hash.slice(1);
    if (hash === "how" || hash === "why") {
      const t = setTimeout(
        () => document.getElementById(hash)?.scrollIntoView({ behavior: "smooth", block: "start" }),
        120,
      );
      return () => clearTimeout(t);
    }
  }, []);

  useEffect(() => {
    persistenceEnabled().then(setCanShare);
    const sharedMatch = window.location.pathname.match(/^\/r\/(.+)$/);
    if (sharedMatch) {
      loadSharedReport(sharedMatch[1])
        .then((shared) => {
          setResult(shared);
          setQuestion(shared.question);
          setLog(shared.log);
          setPhase("done");
        })
        .catch(() => setError("That shared report could not be loaded."));
    }
    const claim = new URLSearchParams(window.location.search).get("verify");
    if (!claim) return;
    setVerifyState({ statement: claim, busy: true });
    verifyClaim(claim, false)
      .then((result) => setVerifyState({ statement: claim, busy: false, result }))
      .catch(() =>
        setVerifyState({ statement: claim, busy: false, error: "Verification failed — backend unreachable or quota reached. Try Sample data mode instead." }),
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run(q: string) {
    let trimmed = q.trim();
    if (phase === "running") return;
    if (!trimmed && (docText || docUrl || extraDocs.length)) {
      trimmed = "Summarize and verify the key claims in this document.";
      setQuestion(trimmed);
    }
    if (!trimmed) return;
    setPhase("running");
    setResult(null);
    setHindi(null);
    setChat([]);
    setChatOpen(false);
    setSelected(null);
    setError("");
    setLog([]);
    setDraftClaims([]);
    setReplayIdx(null);
    setDoneNodes(new Set());
    setActiveNode("planner");
    try {
      const doc = docText || docUrl
        ? { text: docText, title: docTitle || "Document", url: docUrl, webSearch: docWeb }
        : undefined;
      await streamResearch(trimmed, demo, (event) => {
        if (event.type === "claims") {
          setDraftClaims(event.claims);
        } else if (event.type === "log") {
          setLog((prev) => [...prev, ...event.lines]);
          setDoneNodes((prev) => new Set(prev).add(event.node));
          const order = ["planner", "retriever", "writer", "critic", "revise", "critic", "finalize"];
          const next = order[order.indexOf(event.node) + 1];
          setActiveNode(event.node === "revise" ? "writer" : (next ?? ""));
        } else if (event.type === "result") {
          setResult(event.result);
          setPhase("done");
          setActiveNode("");
          const item: HistoryItem = {
            question: trimmed,
            at: new Date().toISOString(),
            result: event.result,
          };
          setHistory((prev) => {
            const next = [item, ...prev].slice(0, 20);
            localStorage.setItem("quadagent-history", JSON.stringify(next));
            return next;
          });
        } else {
          setError(event.message);
          setPhase("ask");
        }
      }, doc, { deep, template, documents: extraDocs });
    } catch (e) {
      setError(
        e instanceof Error
          ? `Could not reach the backend (${e.message}).`
          : "Something went wrong.",
      );
      setPhase("ask");
    }
  }

  async function askFollowup() {
    const q = chatInput.trim();
    if (!q || !result || chatBusy) return;
    setChatBusy(true);
    setChatPending(q);
    setChatInput("");
    try {
      const ans = await followUp(q, result, demo);
      setChat((prev) => [...prev, { q, a: ans.answer, covered: ans.covered }]);
    } catch {
      setChat((prev) => [
        ...prev,
        { q, a: "Could not reach the backend for that follow-up.", covered: true },
      ]);
    } finally {
      setChatBusy(false);
      setChatPending("");
    }
  }

  // Contradiction flagging: verified claims citing different percentages
  // for overlapping subjects deserve a visible warning, not silent trust.
  const contradictions = (() => {
    if (!result) return [] as string[];
    const pct = result.claims.map((c) => {
      const m = c.text.match(/(\d+(?:\.\d+)?)\s*%/);
      return m ? parseFloat(m[1]) : null;
    });
    const flags: string[] = [];
    for (let i = 0; i < result.claims.length; i++) {
      for (let j = i + 1; j < result.claims.length; j++) {
        if (pct[i] === null || pct[j] === null) continue;
        if (Math.abs(pct[i]! - pct[j]!) < 5) continue;
        const wordsI = new Set(result.claims[i].text.toLowerCase().split(/\W+/));
        const shared = result.claims[j].text.toLowerCase().split(/\W+/)
          .filter((w) => w.length > 4 && wordsI.has(w));
        if (shared.length >= 2) {
          flags.push(
            `C${i + 1} says ${pct[i]}% but C${j + 1} says ${pct[j]}% — sources may measure different periods or scopes. Check the quotes.`,
          );
        }
      }
    }
    return flags;
  })();

  const sourceById = new Map<string, Source>(
    (result?.sources ?? []).map((s) => [s.id, s]),
  );
  const v = result?.verification;
  const trustScore = (() => {
    if (!result || !v || v.claims_checked === 0) return 0;
    const survival = v.supported / v.claims_checked;
    const confs = result.claims.map((c) => c.confidence).filter((c): c is number => !!c);
    const avgConf = confs.length ? confs.reduce((a, b) => a + b, 0) / confs.length / 100 : survival;
    return Math.round((0.55 * survival + 0.45 * avgConf) * 100);
  })();
  const landing = phase === "ask" && !result;

  // Logo/brand click: back to the landing page, whatever view is showing.
  // History is kept; report/run view state is cleared.
  function goHome() {
    setResult(null);
    setPhase("ask");
    setLog([]);
    setChat([]);
    setChatOpen(false);
    setSelected(null);
    setError("");
    setHindi(null);
    setReplayIdx(null);
    setDlOpen(false);
    setDlMsg("");
    setShareMsg("");
    setNavActive("");
    window.history.replaceState(null, "", "/");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // Header nav: the #how/#why sections only exist on the landing view, so
  // from a report/running view first return to landing, then scroll.
  function goToSection(id: string) {
    return (e: React.MouseEvent<HTMLAnchorElement>) => {
      e.preventDefault();
      const scroll = () =>
        document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
      window.history.replaceState(null, "", `#${id}`);
      if (landing) {
        scroll();
      } else {
        setResult(null);
        setPhase("ask");
        setLog([]);
        setChatOpen(false);
        setReplayIdx(null);
        requestAnimationFrame(() => requestAnimationFrame(scroll));
      }
    };
  }

  // Scrollspy: highlight the nav word for the section currently in view.
  useEffect(() => {
    if (!landing) {
      setNavActive("");
      return;
    }
    const sections = ["how", "why"]
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => !!el);
    if (!sections.length) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setNavActive(entry.target.id);
        }
      },
      { rootMargin: "-30% 0px -55% 0px" },
    );
    sections.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [landing]);

  return (
    <div
      className="backdrop relative min-h-screen"
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={(e) => { if (e.currentTarget === e.target) setDragging(false); }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        const f = e.dataTransfer.files?.[0];
        if (f) void attachFile(f);
      }}
    >
      {dragging && (
        <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-(--overlay-bg) backdrop-blur-sm">
          <div className="console-panel rounded-3xl border-2 border-dashed px-10 py-9 text-center" style={{ borderColor: "rgba(94,205,200,.7)" }}>
            <p className="mono-label text-accent">Document intake</p>
            <p className="font-display mt-2 text-3xl font-semibold">Drop to research this document</p>
            <p className="mt-2 text-sm text-muted">PDF, .txt, or .md — claims citing it face the same critic panel.</p>
          </div>
        </div>
      )}
      <div className="relative z-10 mx-auto w-full max-w-6xl px-3 pb-16 sm:px-5">
        {/* Nav — sticky glass console bar */}
        <header className="console-panel sticky top-3 z-30 mt-3 flex min-w-0 items-center justify-between gap-2 rounded-2xl px-3 py-2.5 sm:px-4">
          <button
            type="button"
            onClick={goHome}
            className="flex min-w-0 shrink-0 cursor-pointer items-center gap-3 rounded-xl text-left transition hover:opacity-85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            aria-label="QuadAgent — go to landing page"
            title="QuadAgent home"
          >
            <img src="/logo.png" alt="" width={44} height={44} className="h-10 w-10 shrink-0 sm:h-11 sm:w-11" />
            <span className="leading-none">
              <span className="font-display block text-xl font-bold tracking-tight whitespace-nowrap sm:text-[1.35rem]">
                Quad<span className="text-accent italic">Agent</span>
              </span>
              <span className="mono-label mt-1.5 hidden items-center gap-1.5 text-[0.55rem] whitespace-nowrap text-muted lg:flex">
                Self-verifying research
                <span className="inline-flex items-center gap-1 font-bold text-accent">
                  <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-accent" /> LIVE
                </span>
              </span>
            </span>
          </button>

          <nav aria-label="Primary" className="hidden shrink-0 items-stretch rounded-full border border-line/80 bg-bg/40 p-1 xl:flex">
            {[
              ["#how", "How it works"],
              ["#why", "Why verify"],
              ["/benchmark", "Benchmark"],
            ].map(([href, label], i) => (
              <span key={href} className="flex items-stretch">
                {i > 0 && (
                  <span aria-hidden className="mx-0.5 my-1 w-px shrink-0 bg-accent/40" />
                )}
                <a
                  href={href}
                  onClick={href.startsWith("#") ? goToSection(href.slice(1)) : undefined}
                  aria-current={href === `#${navActive}` ? "true" : undefined}
                  className={`mono-label flex items-center rounded-full px-3 py-2 text-[0.62rem] tracking-[0.16em] whitespace-nowrap transition hover:bg-accent/18 hover:text-accent focus-visible:bg-accent/18 focus-visible:text-accent focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent active:bg-accent/28 active:text-accent ${
                    href === `#${navActive}` ? "bg-accent/18 font-bold text-accent" : "text-muted"
                  }`}
                >
                  {label}
                </a>
              </span>
            ))}
          </nav>

          <div className="flex shrink-0 items-center gap-0.5 rounded-full border border-line/70 bg-bg/40 p-1 sm:gap-1">
            <WatchPanel demo={demo} addRequest={watchAdd} onViewReport={(r) => {
              setQuestion(r.question); setResult(r); setLog(r.log ?? []);
              setChat([]); setChatOpen(false); setPhase("done"); setSelected(null);
              window.scrollTo({ top: 0, behavior: "smooth" });
            }} />
            <span className="h-5 w-px bg-line/70" aria-hidden />
            <AuthPanel session={session} setSession={setSession} />
            <span className="h-5 w-px bg-line/70" aria-hidden />
            <ThemeToggle className="flex h-8 shrink-0 items-center gap-2 rounded-full px-2 text-xs font-semibold whitespace-nowrap text-muted transition hover:bg-accent/12 hover:text-accent sm:px-3" />
            <span className="h-5 w-px bg-line/70" aria-hidden />
            <label
              title="Try the full pipeline on built-in sample data — instant, no API quota used. Off = live web research."
              className={`flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-full px-2 text-xs font-semibold whitespace-nowrap transition sm:gap-2 sm:px-3 ${
                demo ? "bg-accent/15 text-accent" : "text-muted hover:bg-accent/12 hover:text-accent"
              }`}
            >
              <input
                type="checkbox"
                aria-label="Sample data mode"
                checked={demo}
                onChange={(e) => setDemo(e.target.checked)}
                className="h-3.5 w-3.5 accent-(--color-accent)"
              />
              <span className="hidden min-[1100px]:inline">Sample data</span>
              <span className="hidden min-[480px]:inline min-[1100px]:hidden">Sample</span>
            </label>
          </div>
        </header>
        <nav aria-label="Sections" className="mt-2 flex gap-2 xl:hidden">
          {[["#how","How it works"],["#why","Why verify"],["/benchmark","Benchmark"]].map(([href,label]) => (
            <a key={href} href={href} onClick={href.startsWith("#") ? goToSection(href.slice(1)) : undefined}
              className="mono-label flex min-h-11 flex-1 items-center justify-center rounded-full border border-line/80 bg-bg/40 px-3 text-[0.62rem] tracking-[0.14em] text-muted transition active:bg-accent/20 active:text-accent">
              {label}
            </a>))}
        </nav>

        {/* Hero */}
        <section className={landing ? "pt-10 sm:pt-16" : "pt-4"}>
          {landing && (
            <div className="rise mx-auto max-w-4xl text-center">
              <p className="flex items-center justify-center gap-4">
                <span className="h-px w-10 bg-gradient-to-r from-transparent to-accent/70 sm:w-20" aria-hidden />
                <span className="mono-label inline-flex items-center gap-2 text-accent">
                  <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-accent" />
                  Multi-agent · Adversarially verified
                </span>
                <span className="h-px w-10 bg-gradient-to-l from-transparent to-accent/70 sm:w-20" aria-hidden />
              </p>
              <h1 className="font-display mt-7 text-[2.9rem] leading-[1.02] font-semibold tracking-tight text-balance sm:text-7xl lg:text-[5.2rem]">
                Research where every claim must{" "}
                <em className="gradient-text">survive its critic.</em>
              </h1>
              <p className="mx-auto mt-6 max-w-xl text-base leading-7 text-muted sm:text-lg">
                Four agents plan, retrieve, write — and then try to disprove
                every claim before it ships. Citation is not verification.
                <span className="text-ink"> QuadAgent does both.</span>
              </p>
            </div>
          )}

          {/* Search */}
          <div className={`rise rise-1 mx-auto ${landing ? "mt-10 max-w-2xl" : "max-w-3xl"}`}>
            <div className="console-panel search-glow flex items-center gap-2 rounded-[1.4rem] p-2 transition">
              <label
                title="Attach a document (PDF, .txt, .md) — or drag & drop it anywhere on the page"
                className="ml-0.5 flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-full text-muted transition hover:bg-accent/15 hover:text-accent"
              >
                <AgentIcon d="M21.4 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" className="h-5 w-5" />
                <input
                  type="file"
                  accept=".pdf,.txt,.md,.png,.jpg,.jpeg,.webp"
                  className="hidden"
                  aria-label="Attach document"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void attachFile(f);
                    e.target.value = "";
                  }}
                />
              </label>
              <input
                ref={inputRef}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && run(question)}
                placeholder="What do you want researched?"
                aria-label="Research question"
                className="min-w-0 flex-1 appearance-none border-none bg-transparent px-1 py-2.5 text-base text-ink shadow-none outline-none ring-0 placeholder:text-muted focus:border-none focus:outline-none focus:ring-0"
              />
              <VoiceButton onText={(t) => setQuestion(t)} />
              <kbd className="hidden rounded-md border border-line px-2 py-0.5 text-xs text-muted md:block">/</kbd>
              <button
                onClick={() => run(question)}
                disabled={phase === "running"}
                className="shrink-0 rounded-xl bg-accent px-4 py-3 text-sm font-extrabold tracking-wide whitespace-nowrap text-bg transition hover:brightness-110 disabled:opacity-50 sm:px-6"
              >
                {phase === "running" ? "Running…" : (<><span className="hidden sm:inline">Run agents →</span><span className="sm:hidden">Run →</span></>)}
              </button>
            </div>

            {(docText || docUrl) ? (
              <div className="mt-3 flex items-center justify-center gap-2 text-xs">
                <span className="rounded-full border border-accent/50 bg-accent/10 px-3 py-1.5 font-semibold text-accent">
                  Attached: {docTitle || docUrl}
                </span>
                <button
                  onClick={() => { setDocText(""); setDocUrl(""); setDocTitle(""); setDocMsg(""); setExtraDocs([]); }}
                  className="font-semibold text-bad transition hover:underline"
                >
                  Remove all
                </button>
                {extraDocs.map((d, i) => (
                  <span key={i} className="rounded-full border border-line px-3 py-1.5 font-semibold">
                    {d.title}
                    <button className="ml-2 text-bad" aria-label={`Remove ${d.title}`}
                      onClick={() => setExtraDocs(extraDocs.filter((_, k) => k !== i))}>×</button>
                  </span>))}
              </div>
            ) : (
              <p className="mt-3 text-center text-xs text-muted">
                Attach a PDF with the paperclip, or drag &amp; drop it anywhere on the page.
              </p>
            )}
            {docMsg && !docOpen && <p className="mt-2 text-center text-xs text-accent">{docMsg}</p>}
            <div className="mt-3 flex flex-wrap items-center justify-center gap-3 text-xs">
              <label className="flex cursor-pointer items-center gap-2 rounded-full border border-line px-3 py-1.5 font-semibold" title="Deep research: more sub-questions, sources and claims — uses roughly 2x free-tier quota per run">
                <input type="checkbox" checked={deep} onChange={(e) => setDeep(e.target.checked)} className="accent-(--color-accent)" />
                Deep research {deep && <span className="text-(--color-warn)">(~2× quota)</span>}
              </label>
              <label className="flex items-center gap-2 rounded-full border border-line px-3 py-1.5 font-semibold">
                Template
                <select value={template} onChange={(e) => setTemplate(e.target.value)}
                  className="bg-transparent font-semibold outline-none" aria-label="Report template">
                  <option value="standard">Standard</option>
                  <option value="market">Market brief</option>
                  <option value="exam">Exam notes</option>
                  <option value="news">News summary</option>
                </select>
              </label>
            </div>
            <JobPanel question={question} demo={demo} onDone={(r) => {
              setResult(r); setLog(r.log); setPhase("done"); setSelected(null);
            }} />

            {landing && (
              <div className="mt-5 grid gap-3 sm:grid-cols-3">
                {EXAMPLES.map((ex, i) => (
                  <button
                    key={ex}
                    onClick={() => { setQuestion(ex); run(ex); }}
                    className="console-panel group rounded-2xl p-4 text-left transition hover:-translate-y-0.5"
                  >
                    <span className="mono-label text-accent">Query 0{i + 1}</span>
                    <span className="font-display mt-2 block text-[1.02rem] leading-6 font-medium text-ink/90">
                      {ex}
                    </span>
                    <span className="mt-2 block font-mono text-[0.68rem] tracking-wider text-accent opacity-0 transition group-hover:opacity-100">
                      RUN AGENTS →
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="no-print mx-auto mt-4 max-w-2xl text-center">
            <button
              onClick={() => setDocOpen(!docOpen)}
              className="rounded-full border border-line bg-card/60 px-5 py-2.5 text-xs font-semibold text-ink transition hover:border-accent hover:text-accent"
              aria-expanded={docOpen}
            >
              {docOpen ? "▾" : "▸"} Research your own document — drag &amp; drop, browse, URL, or paste
              {(docText || docUrl) && <span className="ml-2 rounded-full bg-accent/15 px-2 py-0.5 text-accent">attached</span>}
            </button>
            {docOpen && (
              <div className="console-panel rise mt-3 space-y-3 rounded-3xl p-5 text-left">
                <div
                  onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                  onDrop={(e) => { e.preventDefault(); e.stopPropagation(); setDragging(false); const f = e.dataTransfer.files?.[0]; if (f) void attachFile(f); }}
                  className={`rounded-2xl border-2 border-dashed px-5 py-6 text-center transition ${dragging ? "border-accent bg-accent/10" : "border-line"}`}
                >
                  <p className="text-sm font-semibold text-ink">Drag &amp; drop a PDF or text file here</p>
                  <p className="mt-1 text-xs text-muted">…or drop it anywhere on the page. Max 10 MB.</p>
                  <label className="mt-3 inline-block cursor-pointer rounded-full bg-accent px-5 py-2 text-xs font-bold text-bg transition hover:brightness-110">
                    Browse documents
                    <input
                      type="file"
                      accept=".pdf,.txt,.md,.png,.jpg,.jpeg,.webp"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void attachFile(f);
                      }}
                    />
                  </label>
                </div>
                <input
                  value={docUrl}
                  onChange={(e) => setDocUrl(e.target.value)}
                  placeholder="Paste a URL to research…"
                  aria-label="Document URL"
                  className="w-full rounded-xl border border-line bg-bg px-4 py-2.5 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
                />
                <textarea
                  value={docText}
                  onChange={(e) => { setDocText(e.target.value); setDocTitle("Pasted text"); }}
                  placeholder="…or paste document text here"
                  aria-label="Document text"
                  rows={4}
                  className="w-full rounded-xl border border-line bg-bg px-4 py-2.5 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
                />
                <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
                  <label className="cursor-pointer rounded-full border border-line px-4 py-2 font-semibold transition hover:border-accent hover:text-accent">
                    Upload PDF / text
                    <input
                      type="file"
                      accept=".pdf,.txt,.md,.png,.jpg,.jpeg,.webp"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void attachFile(f);
                      }}
                    />
                  </label>
                  <label className="flex cursor-pointer items-center gap-2">
                    <input type="checkbox" checked={docWeb} onChange={(e) => setDocWeb(e.target.checked)} className="accent-(--color-accent)" />
                    Also search the web
                  </label>
                  {(docText || docUrl) && (
                    <button onClick={() => { setDocText(""); setDocUrl(""); setDocTitle(""); setDocMsg(""); setExtraDocs([]); }}
                      className="font-semibold text-bad transition hover:underline">
                      Remove document
                    </button>
                  )}
                </div>
                {docMsg && <p className="text-xs text-accent">{docMsg}</p>}
                <p className="text-xs leading-5 text-muted">
                  Document chunks join the source store — claims citing them
                  face the same verbatim-quote check and critic panel.
                </p>
              </div>
            )}
          </div>

          {error && (
            <p className="rise mx-auto mt-6 max-w-2xl rounded-2xl border border-bad/40 bg-bad/10 px-5 py-4 text-sm text-bad">
              {error}
            </p>
          )}
        </section>

        {verifyState && (
          <section className="rise mx-auto mt-10 max-w-3xl">
            <div className="console-panel rounded-[2rem] p-6 sm:p-8">
              <p className="mono-label text-accent">Claim verification · single case</p>
              <p className="font-display mt-3 text-2xl leading-snug font-semibold">
                “{verifyState.statement}”
              </p>
              {verifyState.busy && (
                <p className="mt-4 text-sm text-muted">
                  Critic panel checking against live sources<span className="cursor-blink">▌</span>
                </p>
              )}
              {verifyState.error && <p className="mt-4 text-sm text-bad">{verifyState.error}</p>}
              {verifyState.result && (
                <>
                  <p className="mt-4">
                    <span className={`rounded-full border px-3 py-1 text-sm font-bold ${
                      verifyState.result.verdict === "SUPPORTED" ? "border-good/50 text-good" :
                      verifyState.result.verdict === "CONTRADICTED" ? "border-bad/50 text-bad" :
                      "border-warn/50 text-warn"
                    }`}>
                      {verifyState.result.verdict}
                    </span>
                  </p>
                  <p className="mt-3 text-sm leading-6 text-muted">{verifyState.result.reason}</p>
                  {verifyState.result.panel_votes && verifyState.result.panel_votes.length > 1 && (
                    <ul className="mt-3 space-y-1 text-xs">
                      {verifyState.result.panel_votes.map((vote, i) => (
                        <li key={i} className="flex gap-2">
                          <span className="font-mono text-muted">{vote.model}</span>
                          <span className={vote.verdict === "SUPPORTED" ? "font-bold text-good" : "font-bold text-warn"}>
                            {vote.verdict}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <ol className="mt-4 space-y-1.5">
                    {verifyState.result.sources.map((s) => (
                      <li key={s.id} className="text-xs text-muted">
                        <span className="font-mono font-bold text-accent">[{s.id}]</span>{" "}
                        <a href={s.url} target="_blank" rel="noreferrer" className="hover:text-ink hover:underline">
                          {s.title}
                        </a>
                        {s.quality_label && <span> · {s.quality_label} source</span>}
                      </li>
                    ))}
                  </ol>
                  <button
                    onClick={() => { setQuestion(verifyState.statement); setVerifyState(null); run(verifyState.statement); }}
                    className="mt-5 rounded-full bg-accent px-5 py-2.5 text-sm font-bold text-bg transition hover:brightness-110"
                  >
                    Full research on this →
                  </button>
                </>
              )}
            </div>
          </section>
        )}

        {/* Agent Room — mission control */}
        {(phase === "running" || result) && (
          <section className="rise mx-auto mt-10 max-w-3xl" aria-label="Agent room">
            <div className="mb-3 flex items-center justify-between">
              <p className="mono-label text-muted">
                Agent room <span className="text-line">/</span>{" "}
                <span className="text-accent">{phase === "running" ? "session live" : replaying ? "replaying verification" : "session complete"}</span>
              </p>
              {result && phase !== "running" && (
                replaying ? (
                  <button
                    onClick={() => setReplayIdx(null)}
                    className="rounded-full border border-line px-3.5 py-1.5 font-mono text-[0.65rem] font-bold tracking-wider text-muted transition hover:border-accent hover:text-accent"
                  >
                    SKIP REPLAY ⏭
                  </button>
                ) : (
                  <button
                    onClick={() => setReplayIdx(0)}
                    className="rounded-full border border-accent/60 bg-accent/10 px-3.5 py-1.5 font-mono text-[0.65rem] font-bold tracking-wider text-accent transition hover:bg-accent/20"
                  >
                    ▶ REPLAY VERIFICATION
                  </button>
                )
              )}
              {phase === "running" && (
                <span className="inline-flex items-center gap-1.5 font-mono text-[0.65rem] font-bold tracking-[0.18em] text-bad">
                  <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-bad" /> REC
                </span>
              )}
            </div>
            <div className="relative">
              <div className="absolute top-1/2 left-[6%] hidden h-px w-[88%] -translate-y-1/2 bg-line/70 sm:block" aria-hidden />
              {phase === "running" && (
                <span className="flow-packet absolute top-1/2 hidden h-2 w-2 -translate-y-1/2 rounded-full bg-accent shadow-[0_0_12px_rgba(94,205,200,0.95)] sm:block" aria-hidden />
              )}
              <div className="relative grid grid-cols-2 gap-3 select-none sm:grid-cols-4">
                {AGENTS.map((agent, i) => {
                  const active = replaying
                    ? replayNode === agent.node
                    : activeNode === agent.node && phase === "running";
                  const done = replaying
                    ? shownLog.some((l) => l.toLowerCase().startsWith(agent.node))
                    : doneNodes.has(agent.node);
                  const rejected = agent.node === "critic"
                    ? shownLog.filter((l) => l.includes("✗")).length : 0;
                  return (
                    <div
                      key={agent.node}
                      className={`console-panel rounded-2xl p-4 transition-all duration-500 ${
                        active ? "-translate-y-1 shadow-[0_0_40px_rgba(94,205,200,0.30)]" : ""
                      }`}
                      style={active ? { borderColor: "rgba(94,205,200,.85)" } : undefined}
                    >
                      <div className="flex items-center justify-between">
                        <span className="mono-label text-[0.6rem] text-muted">AGT-0{i + 1}</span>
                        <span className={`font-mono text-[0.62rem] font-bold tracking-[0.16em] ${
                          active ? "text-accent" : done ? "text-good" : "text-muted/60"
                        }`}>
                          {active ? "● ACTIVE" : done ? "✓ DONE" : "○ IDLE"}
                        </span>
                      </div>
                      <span className={`mt-3 grid h-11 w-11 place-items-center rounded-xl ring-1 transition ${
                        active ? "bg-accent text-bg ring-accent" : done ? "bg-accent/15 text-accent ring-accent/40" : "bg-bg/60 text-muted ring-line"
                      }`}>
                        <AgentIcon d={agent.icon} />
                      </span>
                      <p className="font-display mt-3 text-lg leading-none font-semibold">{agent.name}</p>
                      <p className="mt-1.5 text-xs leading-5 text-muted">{agent.role}</p>
                      {rejected > 0 && (
                        <p className="mt-2 font-mono text-[0.65rem] font-bold tracking-wider text-bad">
                          {rejected} REJECTED
                        </p>
                      )}
                      {active && <div className="shimmer mt-3 h-1 rounded-full" />}
                    </div>
                  );
                })}
              </div>
            </div>

            {phase === "running" && draftClaims.length > 0 && (
              <div className="mt-4 space-y-2" aria-label="Draft claims streaming in">
                <p className="mono-label text-accent">Draft claims — awaiting critic verdict</p>
                {draftClaims.map((c, i) => (
                  <div key={i} className="console-panel rise rounded-2xl border-dashed px-4 py-3">
                    <p className="font-display text-[1.02rem] leading-6">{c.text} <span className="font-mono text-xs text-accent">[{c.source_id}]</span></p>
                    <p className="mt-1 truncate text-xs text-muted">“{c.quote}”</p>
                  </div>
                ))}
              </div>
            )}

            <div className="console-panel mt-4 overflow-hidden rounded-2xl">
              <div className="flex items-center gap-2 border-b border-line/70 bg-black/30 px-4 py-2.5">
                <span className="h-2.5 w-2.5 rounded-full bg-bad/70" />
                <span className="h-2.5 w-2.5 rounded-full bg-warn/70" />
                <span className="h-2.5 w-2.5 rounded-full bg-good/70" />
                <span className="mono-label ml-2 text-muted">verification.log</span>
                <span className="ml-auto font-mono text-[0.65rem] text-muted/70">
                  {shownLog.length} lines
                </span>
              </div>
              <div ref={logRef} className="terminal max-h-56 overflow-y-auto px-4 py-3 font-mono text-xs leading-6">
                {shownLog.map((line, i) => (
                  <p key={i} className={
                    line.includes("✗") ? "text-bad" :
                    line.startsWith("Final") ? "font-bold text-accent" :
                    line.startsWith("Critic") ? "text-warn" :
                    line.startsWith("Writer revision") ? "text-ink/85" : "text-muted"
                  }>
                    <span className="mr-2 text-accent/60">&gt;</span>{line}
                  </p>
                ))}
                {(phase === "running" || replaying) && (
                  <p className="text-accent">&gt; {replaying ? "replaying" : "working"}<span className="cursor-blink">▌</span></p>
                )}
              </div>
            </div>
          </section>
        )}

        {/* Report */}
        {result && v && (
          <section className="rise mx-auto mt-8 max-w-3xl">
            <article className="console-panel rounded-[2rem] p-6 sm:p-8">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="mono-label text-accent">Verified report · case closed</p>
                  <h2 className="font-display mt-2 text-2xl leading-snug font-semibold sm:text-3xl">
                    {result.question}
                  </h2>
                </div>
                <div className="no-print flex flex-wrap gap-2">
                  <span className="rounded-full border border-line px-3 py-1 text-xs text-muted">
                    {result.mode} mode{result.cached ? " · cached" : ""}
                  </span>
                  <span className="flex items-center gap-1">
                    <select value={lang} onChange={(e) => { setLang(e.target.value); setHindi(null); }} aria-label="Translate claims to"
                      className="rounded-full border border-line bg-transparent px-2 py-1 text-xs font-semibold text-muted">
                      {["Hindi","Urdu","Marathi","Bengali","Tamil","Telugu","Kannada","Malayalam","Gujarati","Punjabi","Spanish","French","German","Arabic"].map((l) => <option key={l} value={l}>{l}</option>)}
                    </select>
                    <button
                      onClick={async () => {
                        if (hindi) { setHindi(null); return; }
                        setHindiBusy(true);
                        try {
                          setHindi(await translateClaims(result.claims.map((c) => c.text), demo, lang));
                        } catch { setHindi(null); }
                        setHindiBusy(false);
                      }}
                      className="rounded-full border border-line px-3 py-1 text-xs font-semibold text-muted transition hover:border-accent hover:text-accent"
                    >
                      {hindiBusy ? "Translating…" : hindi ? "English" : "Translate"}
                    </button>
                  </span>
                  {canShare && (
                    <button
                      onClick={async () => {
                        try {
                          const url = await shareReport(result, sharePublic, session?.access_token, shareGallery);
                          await navigator.clipboard.writeText(url);
                          setShareMsg("Link copied: " + url);
                        } catch {
                          setShareMsg("Sharing failed — try again.");
                        }
                      }}
                      className="rounded-full border border-accent px-3 py-1 text-xs font-semibold text-accent transition hover:bg-accent/15"
                    >
                      Share link
                    </button>
                  )}
                  <button
                    onClick={() => setWatchAdd({ question: result.question, nonce: Date.now() })}
                    title="Auto-check this question on a schedule and alert when verified claims change"
                    className="rounded-full border border-line px-3 py-1 text-xs font-semibold text-muted transition hover:border-accent hover:text-accent"
                  >
                    Watch this question
                  </button>
                  {canShare && session && (
                    <label className="flex items-center gap-1.5 text-xs text-muted" title="Public links open for anyone; private reports stay in My reports">
                      <input type="checkbox" checked={sharePublic} onChange={(e) => setSharePublic(e.target.checked)} className="h-3.5 w-3.5 accent-(--color-accent)" />
                      Public link
                    </label>
                  )}
                  {canShare && (
                    <label className="flex items-center gap-1.5 text-xs text-muted" title="Also list this report in the public gallery">
                      <input type="checkbox" checked={shareGallery} onChange={(e) => setShareGallery(e.target.checked)} className="h-3.5 w-3.5 accent-(--color-accent)" />
                      Publish to gallery
                    </label>
                  )}
                  <div ref={dlRef} className="relative">
                    <button
                      aria-haspopup="menu"
                      aria-expanded={dlOpen}
                      disabled={!!dlBusy}
                      onClick={() => setDlOpen((o) => !o)}
                      className="flex items-center gap-1.5 rounded-full border border-accent bg-accent/10 px-3.5 py-1 text-xs font-bold text-accent transition hover:bg-accent/20 disabled:opacity-60"
                    >
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
                        strokeLinecap="round" strokeLinejoin="round" className="h-3.5 w-3.5" aria-hidden>
                        <path d="M12 3v12m0 0 4.5-4.5M12 15 7.5 10.5M4 19h16" />
                      </svg>
                      {dlBusy ? `Preparing ${dlBusy === "pdf" ? "PDF" : dlBusy === "docx" ? "Word" : "Markdown"}…` : "Download"}
                      <span aria-hidden className={`text-[0.6rem] transition-transform ${dlOpen ? "rotate-180" : ""}`}>▾</span>
                    </button>
                    {dlOpen && (
                      <div role="menu" aria-label="Download report"
                        className="console-panel dropdown-panel absolute right-0 z-30 mt-2 w-60 overflow-hidden rounded-2xl p-1.5 shadow-2xl">
                        {([
                          ["pdf", "PDF document", ".pdf — branded, print-ready"],
                          ["docx", "Word document", ".docx — editable"],
                          ["md", "Markdown", ".md — plain text"],
                        ] as const).map(([kind, label, sub]) => (
                          <button
                            key={kind}
                            role="menuitem"
                            onClick={async () => {
                              setDlOpen(false);
                              setDlBusy(kind); setDlMsg("");
                              try {
                                const dl = await import("./download");
                                if (kind === "pdf") await dl.downloadPdf(result);
                                else if (kind === "docx") await dl.downloadDocx(result);
                                else dl.downloadMarkdown(result);
                              } catch {
                                setDlMsg(`${label} download failed — try again, or pick another format.`);
                              }
                              setDlBusy("");
                            }}
                            className="flex w-full flex-col items-start rounded-xl px-3 py-2 text-left transition hover:bg-accent/10"
                          >
                            <span className="text-sm font-bold text-ink">{label}</span>
                            <span className="text-xs text-muted">{sub}</span>
                          </button>
                        ))}
                        <div className="mx-2 my-1 border-t border-line/70" />
                        <button
                          role="menuitem"
                          onClick={() => { setDlOpen(false); window.print(); }}
                          className="flex w-full flex-col items-start rounded-xl px-3 py-2 text-left transition hover:bg-accent/10"
                        >
                          <span className="text-sm font-bold text-ink">Print</span>
                          <span className="text-xs text-muted">browser print dialog</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {shareMsg && <p className="no-print mt-3 text-xs text-accent">{shareMsg}</p>}
              {dlMsg && <p className="no-print mt-3 text-xs text-bad" role="alert">{dlMsg}</p>}
              {result.summary && (
                <p className="font-display mt-4 border-l-2 border-accent pl-4 text-base leading-7 text-muted italic">
                  {result.summary}
                </p>
              )}

              <div className="mt-4"><ReadAloud result={result} /></div>
              <CitationGraph result={result} />

              {/* Trust console */}
              <div className="console-panel mt-6 flex flex-wrap items-center gap-5 rounded-2xl p-5">
                <TrustRing score={trustScore} />
                <div className="min-w-56 flex-1">
                  <p className="mono-label text-muted">Verification readout</p>
                  <div className="mt-3 grid grid-cols-3 gap-x-4 gap-y-3 sm:grid-cols-6">
                    {[
                      [String(v.claims_checked), "checked", "text-ink"],
                      [String(v.supported), "supported", "text-good"],
                      [String(v.unsupported), "unsupported", "text-warn"],
                      [String(v.contradicted), "contradicted", "text-bad"],
                      [String(v.dropped), "dropped", "text-ink"],
                      [String(v.revision_rounds), v.revision_rounds === 1 ? "revision" : "revisions", "text-ink"],
                    ].map(([num, label, cls]) => (
                      <div key={label}>
                        <p className={`font-display text-2xl leading-none font-semibold ${cls}`}>{num}</p>
                        <p className="mono-label mt-1 text-[0.55rem] text-muted">{label}</p>
                      </div>
                    ))}
                  </div>
                  <div className="mt-4 flex h-1.5 overflow-hidden rounded-full bg-line/40" role="img"
                    aria-label={`${v.supported} of ${v.claims_checked} claims supported`}>
                    <div className="h-full bg-good transition-all duration-700"
                      style={{ width: `${v.claims_checked ? (v.supported / v.claims_checked) * 100 : 0}%` }} />
                    <div className="h-full bg-warn transition-all duration-700"
                      style={{ width: `${v.claims_checked ? (v.unsupported / v.claims_checked) * 100 : 0}%` }} />
                    <div className="h-full bg-bad transition-all duration-700"
                      style={{ width: `${v.claims_checked ? (v.contradicted / v.claims_checked) * 100 : 0}%` }} />
                  </div>
                  {result.sources.some((src) => src.quality_score) && (
                    <p className="mt-3 font-mono text-[0.68rem] tracking-wider text-muted">
                      AVG SOURCE QUALITY{" "}
                      <span className="font-bold text-accent">
                        {Math.round(result.sources.reduce((a, src) => a + (src.quality_score ?? 0), 0) / result.sources.length)}/100
                      </span>
                    </p>
                  )}
                </div>
              </div>

              {result.stats && (
                <p className="mt-3 font-mono text-xs text-muted">
                  {result.stats.seconds}s · {result.stats.llm_calls} LLM calls ·{" "}
                  {result.stats.searches} searches
                  {result.stats.models_used.length > 0 &&
                    ` · ${result.stats.models_used.join(", ")}`}
                </p>
              )}

              {contradictions.length > 0 && (
                <div className="mt-4 rounded-2xl border border-warn/40 bg-warn/8 p-4 text-sm leading-6">
                  <p className="font-bold text-warn">⚠ Possible tension between verified claims</p>
                  {contradictions.map((f, i) => (
                    <p key={i} className="mt-1 text-muted">{f}</p>
                  ))}
                </div>
              )}

              {/* Claim Courtroom */}
              <div className="mt-8 flex items-baseline justify-between">
                <h3 className="font-display text-xl font-semibold">The Claim Courtroom</h3>
                <p className="mono-label text-muted">{result.claims.length} case{result.claims.length === 1 ? "" : "s"} heard</p>
              </div>
              <ol className="mt-4 space-y-4">
                {result.claims.map((claim, i) => {
                  const src = sourceById.get(claim.source_id);
                  const open = selected === claim;
                  return (
                    <li key={i} className="console-panel overflow-hidden rounded-2xl">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line/60 bg-black/25 px-5 py-3">
                        <span className="mono-label text-accent">Case C{i + 1}</span>
                        <span className="font-mono text-[0.65rem] text-muted">
                          round {claim.round} · evidence [{claim.source_id}]
                        </span>
                        {claim.confidence ? (
                          <span className={`ml-auto rounded-full border px-2 py-0.5 font-mono text-[0.65rem] font-bold ${
                            claim.confidence >= 80 ? "border-good/40 text-good" :
                            claim.confidence >= 65 ? "border-accent/40 text-accent" :
                            "border-warn/40 text-warn"
                          }`} title="Confidence: critic panel agreement + source quality + quote specificity">
                            {claim.confidence}% CONFIDENCE
                          </span>
                        ) : null}
                      </div>
                      <div className="relative px-5 py-4">
                        <span className="stamp stamp-in absolute top-4 right-5 text-good" style={{ animationDelay: `${0.15 + i * 0.12}s` }}>
                          Supported
                        </span>
                        <p className="mono-label text-muted">The writer claims</p>
                        <p className="font-display mt-2 max-w-[85%] text-[1.12rem] leading-7 font-medium">
                          {hindi ? (hindi[i] ?? claim.text) : claim.text}
                        </p>
                        <div className="mt-4 grid gap-3 sm:grid-cols-2">
                          <div className="rounded-xl border border-line/60 bg-bg/50 p-3.5">
                            <p className="mono-label text-[0.58rem] text-muted">Evidence — verbatim quote</p>
                            <p className="font-display mt-1.5 text-sm leading-6 italic">“{claim.quote}”</p>
                          </div>
                          <div className="rounded-xl border border-line/60 bg-bg/50 p-3.5">
                            <p className="mono-label text-[0.58rem] text-muted">The critic objects / rules</p>
                            <p className="mt-1.5 text-sm leading-6">
                              <span className="font-mono text-xs font-bold text-good">{claim.verdict}</span>
                              <span className="text-muted"> — {claim.verdict_reason}</span>
                            </p>
                            {claim.panel_votes && claim.panel_votes.length > 1 && (
                              <ul className="mt-2 space-y-1 border-t border-line/50 pt-2">
                                {claim.panel_votes.map((vote, vi) => (
                                  <li key={vi} className="flex flex-wrap gap-x-2 font-mono text-[0.65rem]">
                                    <span className="text-muted">{vote.model}</span>
                                    <span className={vote.verdict === "SUPPORTED" ? "font-bold text-good" : "font-bold text-warn"}>
                                      {vote.verdict}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        </div>
                        {src && (
                          <button
                            onClick={() => setSelected(open ? null : claim)}
                            className="mt-3 font-mono text-[0.68rem] font-bold tracking-wider text-accent transition hover:underline"
                            aria-expanded={open}
                          >
                            {open ? "HIDE SOURCE ↑" : `SOURCE [${claim.source_id}] ↓`}
                          </button>
                        )}
                        {open && src && (
                          <p className="rise mt-2 text-xs leading-5 text-muted">
                            <a href={src.url} target="_blank" rel="noreferrer"
                              className="font-semibold text-accent underline-offset-2 hover:underline">
                              {src.title} ↗
                            </a>
                            {src.quality_label && <> · {src.quality_label} source{src.quality_score ? ` · quality ${src.quality_score}/100` : ""}</>}
                          </p>
                        )}
                      </div>
                    </li>
                  );
                })}
                {result.claims.length === 0 && (
                  <li className="console-panel rounded-2xl p-5 text-sm text-muted">
                    No claim survived the courtroom. That is the system working —
                    try a more specific question.
                  </li>
                )}
              </ol>

              {/* Follow-ups live in their own window, not in the report */}
              <div className="no-print mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-accent/40 bg-accent/8 px-5 py-4">
                <div>
                  <p className="font-display text-lg leading-snug font-semibold">Questions about this report?</p>
                  <p className="mt-0.5 text-xs leading-5 text-muted">
                    Follow-ups open in a separate window — answered only from verified claims.
                  </p>
                </div>
                <button
                  onClick={(e) => { chatOpenerRef.current = e.currentTarget; setChatOpen(true); }}
                  aria-haspopup="dialog"
                  className="relative shrink-0 rounded-full bg-accent px-5 py-2.5 text-sm font-bold text-bg transition hover:opacity-90"
                >
                  Ask a follow-up
                  {chat.length > 0 && (
                    <span className="absolute -top-2 -right-2 grid h-5 min-w-5 place-items-center rounded-full border border-line bg-card px-1 font-mono text-[0.65rem] font-bold text-accent"
                      aria-label={`${chat.length} follow-up answers`}>
                      {chat.length}
                    </span>
                  )}
                </button>
              </div>

              {result.dropped_claims.length > 0 && (
                <div className="mt-8">
                  <div className="flex items-baseline justify-between">
                    <h3 className="font-display text-xl font-semibold text-muted">Dismissed cases</h3>
                    <p className="mono-label text-muted">disclosed, never hidden</p>
                  </div>
                  <ul className="mt-4 space-y-3">
                    {result.dropped_claims.map((claim, i) => (
                      <li key={i} className="relative overflow-hidden rounded-2xl border border-bad/25 bg-bad/5 px-5 py-4">
                        <span className="stamp absolute top-3.5 right-5 text-bad">Dismissed</span>
                        <p className="mono-label text-[0.58rem] text-muted">Case dismissed</p>
                        <p className="font-display mt-1.5 max-w-[85%] leading-6 text-muted line-through decoration-bad/60">
                          {claim.text}
                        </p>
                        <p className="mt-2 text-xs leading-5">
                          <span className="font-mono font-bold text-bad">REASON — </span>
                          <span className="text-muted">{claim.drop_reason || claim.verdict_reason}</span>
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="mt-6 border-t border-line/70 pt-5">
                <h3 className="text-sm font-bold text-muted">Sources</h3>
                <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Filter sources by type">
                  {["all", ...Array.from(new Set(result.sources.map((x) => x.source_type ?? "web")))].map((t) => (
                    <button key={t} onClick={() => setSourceFilter(t)} aria-pressed={sourceFilter === t}
                      className={`rounded-full border px-3 py-1 text-xs font-semibold capitalize transition ${sourceFilter === t ? "border-accent bg-accent/15 text-accent" : "border-line text-muted hover:border-accent hover:text-accent"}`}>
                      {t} ({t === "all" ? result.sources.length : result.sources.filter((x) => (x.source_type ?? "web") === t).length})
                    </button>))}
                </div>
                <ol className="mt-3 space-y-2">
                  {result.sources.filter((s) => sourceFilter === "all" || (s.source_type ?? "web") === sourceFilter).map((s) => (
                    <li key={s.id} className="flex gap-2.5 text-xs leading-5 text-muted">
                      <span className="shrink-0 rounded bg-accent/12 px-1.5 py-0.5 font-mono font-bold text-accent">{s.id}</span>
                      <span className="shrink-0 rounded-full border border-line px-2 py-0.5 font-semibold capitalize">{s.source_type ?? "web"}</span>
                      <a href={s.url} target="_blank" rel="noreferrer"
                        className="underline-offset-2 transition hover:text-ink hover:underline">
                        {s.title}
                      </a>
                      {s.quality_score ? (
                        <span className={`shrink-0 rounded-full border px-2 py-0.5 font-semibold ${
                          s.quality_score >= 80 ? "border-good/40 text-good" :
                          s.quality_score >= 65 ? "border-accent/40 text-accent" :
                          s.quality_score >= 50 ? "border-warn/40 text-warn" :
                          "border-bad/40 text-bad"
                        }`} title={`${s.quality_kind} source`}>
                          {s.quality_label} · {s.quality_score}
                        </span>
                      ) : null}
                      {s.relevance_score ? (
                        <span className="shrink-0 rounded-full border border-accent/40 px-2 py-0.5 font-mono text-[10px] text-accent">
                          relevance {Math.round(s.relevance_score)}{s.semantic_score ? ` · semantic match ${Math.round(s.semantic_score)}` : ""}
                        </span>
                      ) : null}
                    </li>
                  ))}
                </ol>
              </div>
            </article>
          </section>
        )}

        {/* Landing sections */}
        {landing && (
          <>
            <section className="rise rise-2 mx-auto mt-14 max-w-3xl">
              {/* Console preview */}
              <div className="console-panel overflow-hidden rounded-3xl">
                <div className="flex items-center gap-2 border-b border-line/70 bg-black/30 px-4 py-2.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-bad/70" />
                  <span className="h-2.5 w-2.5 rounded-full bg-warn/70" />
                  <span className="h-2.5 w-2.5 rounded-full bg-good/70" />
                  <span className="mono-label ml-2 text-muted">agent-room — preview</span>
                  <span className="ml-auto inline-flex items-center gap-1.5 font-mono text-[0.65rem] font-bold tracking-[0.18em] text-accent">
                    <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-accent" /> LIVE
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-4">
                  {AGENTS.map((agent, i) => (
                    <div key={agent.node} className="rounded-2xl border border-line/70 bg-bg/50 p-3.5"
                      style={agent.node === "critic" ? { borderColor: "rgba(248,113,113,.55)" } : agent.node === "planner" ? { borderColor: "rgba(94,205,200,.7)" } : undefined}>
                      <p className="mono-label text-[0.55rem] text-muted">AGT-0{i + 1}</p>
                      <p className="font-display mt-1.5 text-base font-semibold">{agent.name}</p>
                      <p className={`mt-1 font-mono text-[0.62rem] font-bold tracking-wider ${
                        agent.node === "critic" ? "text-bad" : agent.node === "planner" ? "text-accent" : "text-muted"
                      }`}>
                        {["● ACTIVE", "15 SOURCES", "6 CLAIMS", "4 REJECTED"][i]}
                      </p>
                    </div>
                  ))}
                </div>
                <div className="terminal border-t border-line/70 px-4 py-3 font-mono text-xs leading-6">
                  <p className="text-muted"><span className="mr-2 text-accent/60">&gt;</span>planner: 4 sub-questions</p>
                  <p className="text-bad"><span className="mr-2 text-accent/60">&gt;</span>critic: ✗ unsupported attribution caught</p>
                  <p className="font-bold text-accent"><span className="mr-2 text-accent/60">&gt;</span>final: 4 verified · 0 dropped</p>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-3 text-center sm:grid-cols-4">
                {[
                  ["4", "specialist agents"],
                  ["3", "critic panel models"],
                  ["100%", "claims verified"],
                  ["0", "unverified claims ship"],
                ].map(([num, label]) => (
                  <div key={label} className="console-panel rounded-2xl px-3 py-5">
                    <p className="font-display text-3xl font-semibold text-accent">{num}</p>
                    <p className="mono-label mt-1.5 text-[0.55rem] text-muted">{label}</p>
                  </div>
                ))}
              </div>
            </section>

            <section id="how" className="mt-24 scroll-mt-28">
              <p className="mono-label text-center text-accent">— How it works —</p>
              <h2 className="font-display mx-auto mt-3 max-w-2xl text-center text-4xl font-semibold leading-tight">
                A newsroom, not a chatbot.
              </h2>
              <div className="relative mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {AGENTS.map((agent, i) => (
                  <div key={agent.node} className="console-panel group rounded-3xl p-6 transition hover:-translate-y-1">
                    <div className="flex items-center justify-between">
                      <span className="grid h-11 w-11 place-items-center rounded-2xl bg-accent/12 text-accent ring-1 ring-accent/35">
                        <AgentIcon d={agent.icon} />
                      </span>
                      <span className="font-display text-4xl font-semibold text-line transition group-hover:text-accent/50">
                        {i + 1}
                      </span>
                    </div>
                    <h3 className="mt-4 font-bold">{agent.name}</h3>
                    <p className="mt-1.5 text-sm leading-6 text-muted">
                      {[
                        "Splits your question into checkable sub-questions before anything is searched.",
                        "Gathers live web sources into a store with stable IDs. No ID, no claim.",
                        "Drafts claims that must cite a source ID and a verbatim quote — checked in code.",
                        "A panel of models tries to disprove every claim. Survivors ship; the rest are disclosed.",
                      ][i]}
                    </p>
                  </div>
                ))}
              </div>
            </section>

            <section id="why" className="mt-24 scroll-mt-28">
              <div className="grid items-center gap-10 lg:grid-cols-2">
                <div>
                  <p className="mono-label text-accent">— Why verification matters —</p>
                  <h2 className="font-display mt-3 text-4xl font-semibold leading-tight">
                    Citation is not verification.
                  </h2>
                  <p className="mt-4 leading-7 text-muted">
                    AI tools cite real sources for claims those sources never
                    made — a true quote attached to an overstated sentence.
                    QuadAgent's critic reads the exact quote behind every
                    claim and rejects anything the evidence doesn't fully
                    support: inflated numbers, invented attribution, wider
                    scope. Rejected claims get rewritten or dropped — and
                    dropped claims are disclosed, never hidden.
                  </p>
                </div>
                <div className="console-panel rounded-3xl p-6">
                  <p className="mono-label text-muted">Case file — a real catch, from a live run</p>
                  <p className="font-display mt-3 text-lg leading-7">
                    “RBI data shows UPI accounted for about 83.7% of India's
                    total digital payment volume.”
                  </p>
                  <div className="mt-4 rounded-2xl border border-bad/35 bg-bad/8 p-4 text-sm leading-6">
                    <p className="font-bold text-bad">✗ UNSUPPORTED — Critic</p>
                    <p className="mt-1 text-muted">
                      The quote confirms the 83.7% figure but never attributes
                      it to RBI data. The claim adds a source the evidence
                      doesn't name.
                    </p>
                  </div>
                  <div className="mt-3 rounded-2xl border border-good/35 bg-good/8 p-4 text-sm leading-6">
                    <p className="font-bold text-good">✓ SUPPORTED — after revision</p>
                    <p className="mt-1 text-muted">
                      “UPI accounted for about 83.7% of India's total digital
                      payment volume.” — exactly what the source says.
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <section className="mt-24">
              <div className="console-panel mx-auto max-w-3xl rounded-[2rem] px-6 py-10 text-center sm:px-10">
                <p className="mono-label text-accent">— Measured, not marketed —</p>
                <h2 className="font-display mx-auto mt-3 max-w-xl text-4xl font-semibold leading-tight">
                  Unsupported claims, <em className="gradient-text">counted.</em>
                </h2>
                <div className="mx-auto mt-8 grid max-w-lg grid-cols-2 gap-4">
                  <div className="rounded-2xl border border-bad/35 bg-bad/5 px-4 py-5">
                    <p className="font-display text-4xl font-bold text-bad"><CountUp value={54} suffix=".2%" /></p>
                    <p className="mono-label mt-2 text-[0.55rem] text-muted">Single-model baseline<br />unsupported</p>
                  </div>
                  <div className="rounded-2xl border border-accent/40 bg-accent/5 px-4 py-5">
                    <p className="font-display text-4xl font-bold text-accent"><CountUp value={5} suffix=".6%" /></p>
                    <p className="mono-label mt-2 text-[0.55rem] text-muted">QuadAgent<br />unsupported</p>
                  </div>
                </div>
                <p className="mt-5 font-mono text-[0.68rem] tracking-wider text-muted">
                  PARTIAL RESULTS · 3 OF 50 QUESTIONS · SAME SOURCES, SAME JUDGE
                </p>
                <a href="/benchmark"
                  className="mt-5 inline-block rounded-full border border-accent/60 bg-accent/10 px-5 py-2.5 font-mono text-[0.68rem] font-bold tracking-wider text-accent transition hover:bg-accent/20">
                  OPEN BENCHMARK →
                </a>
              </div>
            </section>

            <section className="mt-24">
              <p className="mono-label text-center text-accent">— Built for trust —</p>
              <h2 className="font-display mx-auto mt-3 max-w-2xl text-center text-4xl font-semibold leading-tight">
                Every number traceable. Every rejection visible.
              </h2>
              <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {[
                  ["Verbatim-quote enforcement", "Quotes are checked character-by-character against source text in code. Fabricated citations die instantly."],
                  ["Multi-model critic panel", "Three different model families vote on each claim. A split panel means no claim ships."],
                  ["Counter-evidence search", "Supported claims still face a search for sources that contradict them."],
                  ["Revision loop", "Rejected claims go back to the writer with the critic's reasons — fix it or lose it."],
                  ["Dropped-claim disclosure", "What didn't survive is shown with reasons. Transparency is a feature, not a footnote."],
                  ["Follow-ups, grounded", "Ask about the report and answers cite only verified claims — never fresh hallucinations."],
                ].map(([title, body]) => (
                  <div key={title} className="console-panel rounded-3xl p-6 transition hover:-translate-y-0.5">
                    <h3 className="font-bold">{title}</h3>
                    <p className="mt-2 text-sm leading-6 text-muted">{body}</p>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}

        {/* History */}
        {history.length > 0 && phase !== "running" && (
          <section className="mx-auto mt-14 max-w-3xl">
            <h2 className="mono-label text-muted">Past sessions</h2>
            <div className="mt-3 space-y-2">
              {history.map((item, i) => (
                <button
                  key={i}
                  onClick={() => {
                    setQuestion(item.question);
                    setResult(item.result);
                    setLog(item.result.log);
                    setChat([]);
                    setChatOpen(false);
                    setPhase("done");
                    setSelected(null);
                  }}
                  className="console-panel flex w-full items-center justify-between rounded-2xl px-5 py-3.5 text-left text-sm transition hover:-translate-y-0.5"
                >
                  <span className="min-w-0 truncate">{item.question}</span>
                  <span className="ml-4 shrink-0 text-xs text-muted">
                    {item.result.verification.supported} verified ·{" "}
                    {new Date(item.at).toLocaleDateString()}
                  </span>
                </button>
              ))}
            </div>
          </section>
        )}

        <footer className="mt-20 border-t border-line/60 pt-8 text-center">
          <p className="font-display text-xl font-bold">
            Quad<span className="text-accent italic">Agent</span>
          </p>
          <p className="mono-label mt-2 text-muted">No claim ships unverified</p>
          <p className="mt-2 text-xs leading-5 text-muted">
            Planner · Retriever · Writer · Critic — no claim ships unverified.
            <br />
            <a href="https://github.com/Ayan20241/quadagent" target="_blank" rel="noreferrer"
              className="font-semibold text-accent underline-offset-2 hover:underline">
              Open source on GitHub ↗
            </a>
            {" · "}
            <a href="/benchmark" className="font-semibold text-accent underline-offset-2 hover:underline">Benchmark</a>
            {" · "}
            <a href="/api-keys" className="font-semibold text-accent underline-offset-2 hover:underline">API keys</a>{" · "}
            <a href="/api-docs" className="font-semibold text-accent underline-offset-2 hover:underline">API docs</a>{" · "}
            <a href="/embed" className="font-semibold text-accent underline-offset-2 hover:underline">Embed</a>{" · "}
            <a href="/extension" className="font-semibold text-accent underline-offset-2 hover:underline">Extension</a>{" · "}
            <a href="/gallery" className="font-semibold text-accent underline-offset-2 hover:underline">Gallery</a>{" · "}
            <a href="/verify" className="font-semibold text-accent underline-offset-2 hover:underline">Verify a claim</a>{" · "}
            <a href="/compare" className="font-semibold text-accent underline-offset-2 hover:underline">Compare</a>{" · "}
            <a href="/digest" className="font-semibold text-accent underline-offset-2 hover:underline">Digest</a>{" · "}
            <a href="/status" className="font-semibold text-accent underline-offset-2 hover:underline">Status</a>{" · "}
            <a href="/metrics" className="font-semibold text-accent underline-offset-2 hover:underline">Metrics</a>
            {" · "}
            <a href="https://github.com/Ayan20241/quadagent/blob/main/docs/BLOG_POST.md" target="_blank" rel="noreferrer"
              className="font-semibold text-accent underline-offset-2 hover:underline">Architecture story</a>
          </p>
        </footer>

        {/* Floating follow-up opener */}
        {result && phase !== "running" && !chatOpen && (
          <button
            onClick={(e) => { chatOpenerRef.current = e.currentTarget; setChatOpen(true); }}
            aria-haspopup="dialog"
            className="rise no-print fixed right-4 bottom-[max(1.25rem,env(safe-area-inset-bottom))] z-30 sm:right-5 flex items-center gap-2 rounded-full bg-accent px-5 py-3 text-sm font-bold text-bg shadow-2xl transition hover:-translate-y-0.5 hover:opacity-95"
            style={{ boxShadow: "0 18px 44px -12px rgba(94,205,200,.55)" }}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
              strokeLinecap="round" strokeLinejoin="round" className="h-4.5 w-4.5" aria-hidden>
              <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
            </svg>
            Ask a follow-up
            {chat.length > 0 && (
              <span className="grid h-5 min-w-5 place-items-center rounded-full bg-bg px-1 font-mono text-[0.65rem] font-bold text-accent"
                aria-label={`${chat.length} follow-up answers`}>
                {chat.length}
              </span>
            )}
          </button>
        )}

        {/* Follow-up window — separate drawer, not part of the report */}
        {chatOpen && result && (
          <>
            <div
              className="backdrop-in no-print fixed inset-0 z-40 bg-black/55 backdrop-blur-[2px]"
              onClick={() => setChatOpen(false)}
              aria-hidden
            />
            <aside
              role="dialog"
              aria-modal="true"
              aria-label="Follow-up questions"
              className="drawer-in no-print fixed top-0 right-0 z-50 flex h-dvh w-full flex-col border-l border-line shadow-2xl sm:w-[26.5rem]"
              style={{ background: "var(--dropdown-bg)" }}
            >
              <div className="flex items-start justify-between gap-3 border-b border-line/70 px-5 py-4">
                <div className="min-w-0">
                  <p className="mono-label text-accent">Follow-up window</p>
                  <h3 className="font-display mt-1 text-xl leading-snug font-semibold">
                    Ask a follow-up
                  </h3>
                  <p className="mt-1 text-xs leading-5 text-muted">
                    Answered only from the verified claims in this report,
                    cited as [C#] — no new unverified facts.
                  </p>
                  <p className="mt-2 truncate font-mono text-[0.65rem] tracking-wider text-muted" title={result.question}>
                    REPORT · {result.question}
                  </p>
                </div>
                <button
                  onClick={() => setChatOpen(false)}
                  aria-label="Close follow-up window"
                  className="grid h-11 w-11 shrink-0 place-items-center rounded-full border border-line text-muted transition hover:border-accent hover:text-accent"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                    strokeLinecap="round" className="h-4 w-4" aria-hidden>
                    <path d="M6 6l12 12M18 6L6 18" />
                  </svg>
                </button>
              </div>

              <div ref={chatScrollRef} className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
                {chat.length === 0 && !chatBusy && (
                  <div className="rise">
                    <p className="text-sm leading-6 text-muted">
                      Ask anything about this report — what a claim means, how
                      two claims compare, what the critic rejected and why.
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {["What does claim C1 mean?", "Which claim is strongest?", "What did the critic reject?"].map((sug) => (
                        <button
                          key={sug}
                          onClick={() => { setChatInput(sug); chatInputRef.current?.focus(); }}
                          className="rounded-full border border-line px-3 py-1.5 text-xs font-semibold text-muted transition hover:border-accent hover:text-accent"
                        >
                          {sug}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {chat.map((turn, i) => (
                  <div key={i} className="rise space-y-2">
                    <div className="flex justify-end">
                      <p className="max-w-[85%] rounded-2xl rounded-br-md border border-accent/40 bg-accent/12 px-4 py-2.5 text-sm leading-6">
                        {turn.q}
                      </p>
                    </div>
                    <div className="max-w-[92%] rounded-2xl rounded-bl-md border border-line/80 bg-bg/60 px-4 py-3">
                      <p className="mono-label text-[0.55rem] text-accent">QuadAgent · verified claims</p>
                      <p className="mt-1.5 text-sm leading-6">{turn.a}</p>
                      {!turn.covered && (
                        <div className="mt-2.5 border-t border-line/60 pt-2.5">
                          <p className="text-xs leading-5 text-warn">
                            Not covered by this report's verified claims.
                          </p>
                          <button
                            onClick={() => { setChatOpen(false); setQuestion(turn.q); run(turn.q); }}
                            className="mt-2 rounded-full border border-accent px-3.5 py-1.5 text-xs font-bold text-accent transition hover:bg-accent/15"
                          >
                            Research this fresh →
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                {chatBusy && (
                  <div className="rise space-y-2" aria-live="polite">
                    {chatPending && (
                      <div className="flex justify-end">
                        <p className="max-w-[85%] rounded-2xl rounded-br-md border border-accent/40 bg-accent/12 px-4 py-2.5 text-sm leading-6">
                          {chatPending}
                        </p>
                      </div>
                    )}
                    <p className="font-mono text-xs tracking-wider text-muted">
                      <span className="pulse-dot mr-2 inline-block h-1.5 w-1.5 rounded-full bg-accent align-middle" />
                      CHECKING VERIFIED CLAIMS…
                    </p>
                  </div>
                )}
              </div>

              <div className="border-t border-line/70 px-5 py-4">
                <div className="flex gap-2">
                  <input
                    ref={chatInputRef}
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && askFollowup()}
                    placeholder="e.g. What does claim C1 mean?"
                    aria-label="Follow-up question"
                    className="min-w-0 flex-1 appearance-none rounded-full border border-line bg-bg px-4 py-2.5 text-sm text-ink shadow-none outline-none ring-0 placeholder:text-muted focus:border-accent focus:outline-none focus:ring-0"
                  />
                  <button
                    onClick={askFollowup}
                    disabled={chatBusy || !chatInput.trim()}
                    className="shrink-0 rounded-full bg-accent px-5 py-2.5 text-sm font-bold text-bg transition hover:opacity-90 disabled:opacity-50"
                  >
                    {chatBusy ? "Thinking…" : "Ask"}
                  </button>
                </div>
                <p className="mt-2 text-center font-mono text-[0.62rem] tracking-wider text-muted">
                  ESC OR TAP OUTSIDE TO CLOSE · ANSWERS CITE [C#]
                </p>
              </div>
            </aside>
          </>
        )}
      </div>
    </div>
  );
}
