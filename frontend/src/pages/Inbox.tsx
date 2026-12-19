import { useEffect, useMemo, useState } from "react";
import EmailDetail from "../components/EmailDetail";
import ReplyEditor from "../components/ReplyEditor";
import { Badge, Button, EmptyState, Skeleton, Spinner, cx, inputClass } from "../components/ui";
import {
  EMPTY_FILTERS, PRIORITY_META, TONE_CLASSES, TRIAGE_META, filterRecords, formatMoney, initials,
  relativeTime, sortRecords, type InboxFilters, type SortKey,
} from "../lib";
import type { Record_ } from "../types";

function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const onChange = () => setMatches(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [query]);
  return matches;
}

export default function Inbox({
  records, loading, filters, setFilters, sortBy, setSortBy, selectedId, setSelectedId,
  onReject, onReopen, rejecting, onChanged, onNotice, onError, onSeed, seeding, onCompose,
}: {
  records: Record_[];
  loading: boolean;
  filters: InboxFilters;
  setFilters: (f: InboxFilters) => void;
  sortBy: SortKey;
  setSortBy: (s: SortKey) => void;
  selectedId: number | null;
  setSelectedId: (id: number | null) => void;
  onReject: (id: number) => void;
  onReopen: (id: number) => void;
  rejecting: boolean;
  onChanged: () => Promise<void>;
  onNotice: (m: string) => void;
  onError: (m: string) => void;
  onSeed: () => void;
  seeding: boolean;
  onCompose: () => void;
}) {
  const wide = useMediaQuery("(min-width: 1536px)");
  const visible = useMemo(() => sortRecords(filterRecords(records, filters), sortBy), [records, filters, sortBy]);
  const selected = records.find((r) => r.id === selectedId) ?? null;
  const activeFilters = filters.search !== "" || filters.triage !== "all" || filters.priority !== "all" || filters.status !== "all";

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(300px,360px)_1fr] 2xl:grid-cols-[340px_minmax(0,1fr)_420px]">
      {/* list */}
      <section className={cx("min-w-0 space-y-3", selected && "hidden lg:block")} aria-label="Inbox">
        <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
          <input type="search" className={inputClass} placeholder="Search brand, subject, sender…" value={filters.search}
            onChange={(e) => setFilters({ ...filters, search: e.target.value })} aria-label="Search inbox" />
          <div className="grid grid-cols-2 gap-2">
            <select className={inputClass} aria-label="Filter by classification" value={filters.triage}
              onChange={(e) => setFilters({ ...filters, triage: e.target.value as InboxFilters["triage"] })}>
              <option value="all">All classifications</option>
              {Object.entries(TRIAGE_META).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
            <select className={inputClass} aria-label="Filter by priority" value={filters.priority}
              onChange={(e) => setFilters({ ...filters, priority: e.target.value as InboxFilters["priority"] })}>
              <option value="all">All priorities</option>
              {Object.entries(PRIORITY_META).map(([k, v]) => <option key={k} value={k}>{k} · {v.label}</option>)}
            </select>
            <select className={inputClass} aria-label="Filter by status" value={filters.status}
              onChange={(e) => setFilters({ ...filters, status: e.target.value as InboxFilters["status"] })}>
              <option value="all">All statuses</option>
              <option value="pending_review">Pending review</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
            <select className={inputClass} aria-label="Sort" value={sortBy} onChange={(e) => setSortBy(e.target.value as SortKey)}>
              <option value="priority">Sort: priority</option>
              <option value="score">Sort: opportunity score</option>
              <option value="value">Sort: deal value</option>
              <option value="risk">Sort: scam risk</option>
              <option value="newest">Sort: newest</option>
            </select>
          </div>
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>{visible.length} of {records.length} emails</span>
            {activeFilters && <button className="font-medium text-indigo-600 hover:underline" onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</button>}
          </div>
        </div>

        {loading && records.length === 0 ? (
          <div className="space-y-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div>
        ) : records.length === 0 ? (
          <EmptyState title="Inbox is empty" body="Analyze an email or load the fictional sample set."
            action={<div className="flex gap-2"><Button variant="primary" onClick={onCompose}>New email</Button><Button onClick={onSeed} disabled={seeding}>{seeding && <Spinner />}Load sample data</Button></div>} />
        ) : visible.length === 0 ? (
          <EmptyState title="No matches" body="No emails match these filters." action={<Button onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</Button>} />
        ) : (
          <ul className="space-y-2">
            {visible.map((r) => {
              const a = r.analysis;
              const t = TRIAGE_META[a.triage];
              const p = a.opportunity.priority;
              return (
                <li key={r.id}>
                  <button onClick={() => setSelectedId(r.id)} aria-current={r.id === selectedId}
                    className={cx("w-full rounded-xl border bg-white p-3 text-left shadow-sm transition hover:border-indigo-300",
                      r.id === selectedId ? "border-indigo-500 ring-2 ring-indigo-500/20" : "border-slate-200",
                      r.status !== "pending_review" && "opacity-75")}>
                    <div className="flex items-start gap-3">
                      <span className={cx("grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold text-white", TONE_CLASSES[t.tone].bar)}>
                        {initials(a.deal.brand_name ?? r.sender)}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <p className="truncate text-sm font-semibold text-slate-800">{a.deal.brand_name ?? r.sender ?? `Email #${r.id}`}</p>
                          <span className="shrink-0 text-[11px] text-slate-400">{relativeTime(r.created_at)}</span>
                        </div>
                        <p className="truncate text-sm text-slate-600">{r.subject ?? "(no subject)"}</p>
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          <Badge tone={t.tone} dot>{t.short}</Badge>
                          <Badge tone={PRIORITY_META[p].tone}>{p}</Badge>
                          {a.deal.budget_amount != null && <span className="text-xs font-medium tabular-nums text-slate-700">{formatMoney(a.deal.budget_amount, a.deal.currency)}</span>}
                          <span className="ml-auto text-xs tabular-nums text-slate-500">Score <b className="text-slate-800">{a.opportunity.score}</b></span>
                        </div>
                        {r.status !== "pending_review" && <p className={cx("mt-1 text-[11px] font-medium capitalize", r.status === "approved" ? "text-emerald-600" : "text-slate-400")}>{r.status}</p>}
                      </div>
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* detail + editor */}
      {selected ? (
        <>
          <section className="min-w-0 space-y-3" aria-label="Email detail">
            <div className="flex items-center justify-between gap-2">
              <Button variant="ghost" size="sm" className="lg:hidden" onClick={() => setSelectedId(null)}>← Inbox</Button>
              <div className="ml-auto flex gap-2">
                {selected.status === "pending_review" ? (
                  <Button variant="danger" size="sm" onClick={() => onReject(selected.id)} disabled={rejecting}>
                    {rejecting && <Spinner />}Reject opportunity
                  </Button>
                ) : (
                  <Button size="sm" onClick={() => onReopen(selected.id)} disabled={rejecting}>
                    {rejecting && <Spinner />}Reopen ({selected.status})
                  </Button>
                )}
              </div>
            </div>
            <EmailDetail key={selected.id} record={selected} />
            {!wide && <ReplyEditor key={`r-${selected.id}`} record={selected} onChanged={onChanged} onNotice={onNotice} onError={onError} />}
          </section>
          {wide && (
            <section className="min-w-0" aria-label="Response editor">
              <div className="sticky top-20">
                <ReplyEditor key={`r-${selected.id}`} record={selected} onChanged={onChanged} onNotice={onNotice} onError={onError} />
              </div>
            </section>
          )}
        </>
      ) : (
        <section className="hidden lg:block 2xl:col-span-2">
          {records.length > 0 && <EmptyState title="Select an email" body="Choose an email from the inbox to see the AI analysis and response draft." />}
        </section>
      )}
    </div>
  );
}
