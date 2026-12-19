// Pure helpers (no React) so they can be unit-tested with Vitest.
import type { Priority, Record_, ReviewStatus, Triage } from "./types";

export const pretty = (s: string) => s.replace(/_/g, " ");

export const TRIAGE_META: Record<Triage, { label: string; short: string; tone: Tone }> = {
  legitimate_opportunity: { label: "Legitimate opportunity", short: "Legitimate", tone: "emerald" },
  uncertain_needs_review: { label: "Needs review", short: "Review", tone: "amber" },
  suspicious_possible_scam: { label: "Suspicious: possible scam", short: "Suspicious", tone: "rose" },
  spam: { label: "Spam", short: "Spam", tone: "slate" },
};

export const PRIORITY_META: Record<Priority, { label: string; tone: Tone }> = {
  P1: { label: "Pursue now", tone: "emerald" },
  P2: { label: "Worth pursuing", tone: "sky" },
  P3: { label: "Low priority", tone: "amber" },
  P4: { label: "Do not pursue", tone: "rose" },
};

export type Tone = "emerald" | "amber" | "rose" | "slate" | "sky" | "indigo";

export const TONE_CLASSES: Record<Tone, { badge: string; dot: string; bar: string; text: string }> = {
  emerald: { badge: "bg-emerald-50 text-emerald-700 ring-emerald-600/20", dot: "bg-emerald-500", bar: "bg-emerald-500", text: "text-emerald-600" },
  amber: { badge: "bg-amber-50 text-amber-800 ring-amber-600/20", dot: "bg-amber-500", bar: "bg-amber-500", text: "text-amber-600" },
  rose: { badge: "bg-rose-50 text-rose-700 ring-rose-600/20", dot: "bg-rose-500", bar: "bg-rose-500", text: "text-rose-600" },
  slate: { badge: "bg-slate-100 text-slate-600 ring-slate-500/20", dot: "bg-slate-400", bar: "bg-slate-400", text: "text-slate-500" },
  sky: { badge: "bg-sky-50 text-sky-700 ring-sky-600/20", dot: "bg-sky-500", bar: "bg-sky-500", text: "text-sky-600" },
  indigo: { badge: "bg-indigo-50 text-indigo-700 ring-indigo-600/20", dot: "bg-indigo-500", bar: "bg-indigo-500", text: "text-indigo-600" },
};

export const scoreTone = (score: number): Tone => (score >= 70 ? "emerald" : score >= 40 ? "amber" : "rose");
export const riskTone = (level: string): Tone =>
  level === "low" ? "emerald" : level === "medium" ? "amber" : "rose";

export function formatMoney(amount: number, currency: string | null | undefined): string {
  const cur = (currency || "").toUpperCase();
  if (["USD", "EUR", "GBP"].includes(cur)) {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(amount);
  }
  return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(amount)}${cur && cur !== "UNKNOWN" ? ` ${cur}` : ""}`;
}

/** Never adds different currencies together: returns one string per currency. */
export function formatValueByCurrency(byCurrency: Record<string, number>): string[] {
  return Object.entries(byCurrency)
    .sort(([, a], [, b]) => b - a)
    .map(([cur, amount]) => formatMoney(amount, cur === "unknown" ? null : cur));
}

export interface InboxFilters {
  search: string;
  triage: Triage | "all";
  priority: Priority | "all";
  status: ReviewStatus | "all";
}

export const EMPTY_FILTERS: InboxFilters = { search: "", triage: "all", priority: "all", status: "all" };

export function filterRecords(records: Record_[], f: InboxFilters): Record_[] {
  const q = f.search.trim().toLowerCase();
  return records.filter((r) => {
    const a = r.analysis;
    if (f.triage !== "all" && a.triage !== f.triage) return false;
    if (f.priority !== "all" && a.opportunity.priority !== f.priority) return false;
    if (f.status !== "all" && r.status !== f.status) return false;
    if (!q) return true;
    const haystack = [r.subject, r.sender, a.deal.brand_name, r.body].filter(Boolean).join(" ").toLowerCase();
    return haystack.includes(q);
  });
}

export type SortKey = "priority" | "score" | "risk" | "value" | "newest";

const PRIORITY_RANK: Record<Priority, number> = { P1: 0, P2: 1, P3: 2, P4: 3 };

export function sortRecords(records: Record_[], key: SortKey): Record_[] {
  const list = [...records];
  const byNewest = (a: Record_, b: Record_) => b.id - a.id;
  switch (key) {
    case "priority":
      return list.sort((a, b) =>
        PRIORITY_RANK[a.analysis.opportunity.priority] - PRIORITY_RANK[b.analysis.opportunity.priority]
        || b.analysis.opportunity.score - a.analysis.opportunity.score || byNewest(a, b));
    case "score":
      return list.sort((a, b) => b.analysis.opportunity.score - a.analysis.opportunity.score || byNewest(a, b));
    case "risk":
      return list.sort((a, b) => b.analysis.risk.score - a.analysis.risk.score || byNewest(a, b));
    case "value":
      // Emails without a stated amount go last; they are never treated as zero-value deals.
      return list.sort((a, b) => {
        const va = a.analysis.deal.budget_amount, vb = b.analysis.deal.budget_amount;
        if (va == null && vb == null) return byNewest(a, b);
        if (va == null) return 1;
        if (vb == null) return -1;
        return vb - va || byNewest(a, b);
      });
    default:
      return list.sort(byNewest);
  }
}

export function relativeTime(iso: string, now: Date = new Date()): string {
  const then = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  const s = Math.max(0, Math.round((now.getTime() - then.getTime()) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function initials(name: string | null | undefined): string {
  if (!name) return "?";
  const parts = name.replace(/[^A-Za-z0-9 ]/g, " ").trim().split(/\s+/);
  return (parts[0]?.[0] ?? "?").toUpperCase() + (parts[1]?.[0] ?? "").toUpperCase();
}
