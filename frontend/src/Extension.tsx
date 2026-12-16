import { ThemeToggle } from "./theme";

export default function Extension() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <header className="console-panel flex items-center justify-between rounded-2xl px-4 py-3">
        <a href="/" className="font-bold">← QuadAgent</a>
        <span className="mono-label text-accent">Browser extension</span>
        <ThemeToggle />
      </header>
      <h1 className="mt-8 font-serif text-3xl">Verify any text, anywhere</h1>
      <p className="mt-2 text-sm text-muted">Select text on any page → right-click → <b>Verify with QuadAgent</b>. The claim opens in the <a href="/verify" className="text-accent hover:underline">claim checker</a> and is judged against live sources.</p>
      <div className="console-panel mt-6 rounded-2xl p-5 text-sm leading-7">
        <p className="mono-label text-accent">Install — free, developer mode</p>
        <ol className="mt-2 list-decimal space-y-1 pl-5">
          <li>Download/clone the repo: <a href="https://github.com/Ayan20241/quadagent" target="_blank" rel="noreferrer" className="text-accent hover:underline">github.com/Ayan20241/quadagent</a> (extension is in the <code>extension/</code> folder)</li>
          <li>Open <code>chrome://extensions</code> (or <code>edge://extensions</code>)</li>
          <li>Turn on <b>Developer mode</b> (top-right)</li>
          <li>Click <b>Load unpacked</b> and select the <code>extension/</code> folder</li>
          <li>Select text anywhere, right-click, choose <b>Verify with QuadAgent</b></li>
        </ol>
        <p className="mt-3 text-xs text-muted">Chrome Web Store listing needs a $5 developer account — not required for personal use via Load unpacked. That paid step is the project owner's decision.</p>
      </div>
    </div>
  );
}
