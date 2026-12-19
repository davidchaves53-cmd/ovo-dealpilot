import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import Compose from "./components/Compose";
import { Alert, Button, Spinner, cx } from "./components/ui";
import { EMPTY_FILTERS, type InboxFilters, type SortKey } from "./lib";
import Inbox from "./pages/Inbox";
import Overview from "./pages/Overview";
import SettingsPage from "./pages/SettingsPage";
import type { Metrics, Priority, Record_, Triage } from "./types";

type View = "overview" | "inbox" | "settings";

const NAV: { id: View; label: string; icon: string }[] = [
  { id: "overview", label: "Overview", icon: "▦" },
  { id: "inbox", label: "Inbox", icon: "✉" },
  { id: "settings", label: "Settings", icon: "⚙" },
];

const TITLES: Record<View, { title: string; sub: string }> = {
  overview: { title: "Overview", sub: "Your brand inbox at a glance" },
  inbox: { title: "Opportunity inbox", sub: "Triage, review and answer brand emails" },
  settings: { title: "Settings", sub: "Creator profile, scoring and fraud-risk thresholds" },
};

export default function App() {
  const [view, setView] = useState<View>("overview");
  const [records, setRecords] = useState<Record_[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [online, setOnline] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filters, setFilters] = useState<InboxFilters>(EMPTY_FILTERS);
  const [sortBy, setSortBy] = useState<SortKey>("priority");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [composing, setComposing] = useState(false);
  const [busy, setBusy] = useState<null | "analyze" | "seed" | "reject">(null);

  const refresh = useCallback(async () => {
    try {
      const [list, m] = await Promise.all([api.list(), api.metrics()]);
      setRecords(list); setMetrics(m); setOnline(true);
    } catch (e) {
      setOnline(false);
      setError(`Can't reach the DealPilot API. Start the backend (uvicorn main:app --reload) and retry. (${e instanceof Error ? e.message : e})`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    if (!notice) return;
    const t = setTimeout(() => setNotice(null), 6000);
    return () => clearTimeout(t);
  }, [notice]);

  async function run<T>(kind: "analyze" | "seed" | "reject", fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(kind); setError(null);
    try { return await fn(); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); return undefined; }
    finally { setBusy(null); }
  }

  async function analyze(email: { sender?: string; subject?: string; body: string }) {
    const rec = await run("analyze", () => api.analyze(email));
    if (!rec) return;
    setComposing(false);
    await refresh();
    setFilters(EMPTY_FILTERS);
    setView("inbox");
    setSelectedId(rec.id);
    setNotice(rec.duplicate_of ? `Analyzed. This email was already in the inbox as #${rec.duplicate_of}.` : "Email analyzed.");
  }

  async function seed() {
    const res = await run("seed", () => api.seed());
    if (!res) return;
    await refresh();
    setNotice(`Loaded ${res.added} synthetic emails${res.skipped ? ` (${res.skipped} already present)` : ""}. ${res.note}`);
  }

  async function reopen(id: number) {
    if (await run("reject", () => api.reopen(id))) {
      await refresh();
      setNotice("Decision reopened. The email is pending review again.");
    }
  }

  async function exportArena() {
    const data = await run("seed", () => api.exportArena());
    if (!data) return;
    const blob = new Blob([JSON.stringify(data.records, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = data.official_format ? "answers.json" : "internal_export.json";
    a.click();
    URL.revokeObjectURL(a.href);
    const check = data.validation.ok ? "validation passed" : `validation problems: ${data.validation.problems.join("; ")}`;
    setNotice(data.official_format
      ? `Exported ${data.records.length} records in the official format (${check}).`
      : `Exported ${data.records.length} records in DealPilot's internal format (${check}). Official Arena format: ${data.status}.`);
  }

  async function reject(id: number) {
    if (await run("reject", () => api.reject(id))) {
      await refresh();
      setNotice("Opportunity rejected. Nothing was sent.");
    }
  }

  function openInbox(preset?: { triage?: Triage; priority?: Priority; status?: "pending_review" }) {
    setFilters({ ...EMPTY_FILTERS, ...preset });
    setSelectedId(null);
    setView("inbox");
  }

  const pendingCount = records.filter((r) => r.status === "pending_review" && r.analysis.triage !== "spam").length;

  return (
    <div className="min-h-full lg:pl-60">
      {/* sidebar (desktop) */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col bg-slate-900 lg:flex">
        <div className="flex h-16 items-center gap-2.5 px-5">
          <span className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-indigo-400 to-violet-600 text-sm font-bold text-white">D</span>
          <div><p className="text-sm font-semibold text-white">DealPilot</p><p className="text-[11px] text-slate-400">by OVO</p></div>
        </div>
        <nav className="flex-1 space-y-1 px-3 py-2">
          {NAV.map((n) => (
            <button key={n.id} onClick={() => setView(n.id)}
              className={cx("flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
                view === n.id ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-white")}>
              <span className="w-4 text-center" aria-hidden>{n.icon}</span>{n.label}
              {n.id === "inbox" && pendingCount > 0 && <span className="ml-auto rounded-full bg-indigo-500 px-2 py-0.5 text-[11px] font-semibold text-white">{pendingCount}</span>}
            </button>
          ))}
        </nav>
        <div className="m-3 rounded-lg bg-white/5 p-3 text-[11px] leading-relaxed text-slate-400">
          <span className={cx("mr-1.5 inline-block size-2 rounded-full", online ? "bg-emerald-400" : online === false ? "bg-rose-400" : "bg-slate-500")} />
          {online ? "API connected" : online === false ? "API offline" : "Connecting…"}
          <p className="mt-1">Drafts only. DealPilot never sends email.</p>
        </div>
      </aside>

      {/* top bar */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="flex h-16 items-center gap-3 px-4 sm:px-6">
          <span className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-indigo-400 to-violet-600 text-sm font-bold text-white lg:hidden">D</span>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold text-slate-900">{TITLES[view].title}</h1>
            <p className="hidden truncate text-xs text-slate-500 sm:block">{TITLES[view].sub}</p>
          </div>
          <Button size="sm" onClick={() => void refresh()} aria-label="Refresh" title="Refresh">↻</Button>
          {records.length > 0 && view !== "settings" && (
            <span className="hidden sm:block"><Button size="sm" onClick={exportArena} disabled={busy !== null}>Export</Button></span>
          )}
          {records.length > 0 && view !== "settings" && (
            <span className="hidden sm:block"><Button size="sm" onClick={seed} disabled={busy === "seed"}>{busy === "seed" && <Spinner />}Load samples</Button></span>
          )}
          <Button size="sm" variant="primary" onClick={() => setComposing(true)}>+ <span className="hidden sm:inline">New email</span></Button>
        </div>
        {/* mobile nav */}
        <nav className="flex border-t border-slate-100 lg:hidden">
          {NAV.map((n) => (
            <button key={n.id} onClick={() => setView(n.id)}
              className={cx("flex-1 py-2.5 text-xs font-medium", view === n.id ? "border-b-2 border-indigo-600 text-indigo-700" : "text-slate-500")}>
              {n.label}{n.id === "inbox" && pendingCount > 0 ? ` (${pendingCount})` : ""}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-[1600px] space-y-4 px-4 py-6 sm:px-6">
        {error && <Alert tone="error" onClose={() => setError(null)}>{error}{online === false && <> <button className="ml-2 font-semibold underline" onClick={() => void refresh()}>Retry</button></>}</Alert>}
        {notice && <Alert tone="success" onClose={() => setNotice(null)}>{notice}</Alert>}

        {view === "overview" && (
          <Overview metrics={metrics} records={records} loading={loading}
            onOpen={(id) => { setFilters(EMPTY_FILTERS); setSelectedId(id); setView("inbox"); }}
            onOpenInbox={openInbox} onSeed={seed} seeding={busy === "seed"} />
        )}
        {view === "inbox" && (
          <Inbox records={records} loading={loading} filters={filters} setFilters={setFilters}
            sortBy={sortBy} setSortBy={setSortBy} selectedId={selectedId} setSelectedId={setSelectedId}
            onReject={reject} onReopen={reopen} rejecting={busy === "reject"} onChanged={refresh}
            onNotice={setNotice} onError={setError} onSeed={seed} seeding={busy === "seed"} onCompose={() => setComposing(true)} />
        )}
        {view === "settings" && (
          <SettingsPage onSaved={async (n) => { await refresh(); setNotice(`Settings saved. Re-scored ${n} email${n === 1 ? "" : "s"}.`); }} />
        )}
      </main>

      {composing && <Compose onClose={() => setComposing(false)} onSubmit={analyze} busy={busy === "analyze"} />}
    </div>
  );
}
