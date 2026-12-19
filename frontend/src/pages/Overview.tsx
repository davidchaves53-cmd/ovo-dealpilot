import type { ReactNode } from "react";
import { Badge, Bar, Button, Card, EmptyState, Skeleton, Spinner, cx } from "../components/ui";
import { PRIORITY_META, TONE_CLASSES, TRIAGE_META, formatMoney, formatValueByCurrency, scoreTone } from "../lib";
import type { Metrics, Priority, Record_, Triage } from "../types";

function Kpi({ label, value, sub, accent, icon, onClick }: {
  label: string; value: ReactNode; sub?: ReactNode; accent: string; icon: string; onClick?: () => void;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag onClick={onClick}
      className={cx("group flex w-full flex-col rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm",
        onClick && "transition hover:border-indigo-300 hover:shadow-md")}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</span>
        <span className={cx("grid size-8 place-items-center rounded-lg text-sm", accent)} aria-hidden>{icon}</span>
      </div>
      <div className="mt-3 text-xl font-semibold sm:text-2xl tabular-nums tracking-tight text-slate-900">{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500">{sub}</div>}
    </Tag>
  );
}

const TRIAGE_ORDER: Triage[] = ["legitimate_opportunity", "uncertain_needs_review", "suspicious_possible_scam", "spam"];
const PRIORITIES: Priority[] = ["P1", "P2", "P3", "P4"];

export default function Overview({ metrics, records, loading, onOpen, onOpenInbox, onSeed, seeding }: {
  metrics: Metrics | null;
  records: Record_[];
  loading: boolean;
  onOpen: (id: number) => void;
  onOpenInbox: (preset?: { triage?: Triage; priority?: Priority; status?: "pending_review" }) => void;
  onSeed: () => void;
  seeding: boolean;
}) {
  if (loading && !metrics) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-28" />)}
        <Skeleton className="h-64 sm:col-span-2 xl:col-span-3" /><Skeleton className="h-64 sm:col-span-2" />
      </div>
    );
  }
  if (!metrics || metrics.total_processed === 0) {
    return (
      <EmptyState title="No emails processed yet"
        body="Analyze a brand email, or load the fictional sample set to explore the dashboard."
        action={<Button variant="primary" onClick={onSeed} disabled={seeding}>{seeding && <Spinner />}Load sample data</Button>} />
    );
  }

  const value = formatValueByCurrency(metrics.potential_value.by_currency);
  const total = metrics.total_processed;
  const top = records
    .filter((r) => r.status !== "rejected" && (r.analysis.opportunity.priority === "P1" || r.analysis.opportunity.priority === "P2"))
    .sort((a, b) => b.analysis.opportunity.score - a.analysis.opportunity.score)
    .slice(0, 5);
  const alerts = records
    .filter((r) => r.analysis.triage === "suspicious_possible_scam" && r.status === "pending_review")
    .sort((a, b) => b.analysis.risk.score - a.analysis.risk.score)
    .slice(0, 4);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
        <Kpi label="Emails processed" value={total} icon="✉" accent="bg-slate-100 text-slate-600"
          sub={`avg ${metrics.avg_processing_ms.toFixed(1)} ms per email`} onClick={() => onOpenInbox()} />
        <Kpi label="Legitimate" value={metrics.legitimate} icon="✓" accent="bg-emerald-50 text-emerald-600"
          sub={`${Math.round((metrics.legitimate / total) * 100)}% of inbox`}
          onClick={() => onOpenInbox({ triage: "legitimate_opportunity" })} />
        <Kpi label="Needs review" value={metrics.needs_review} icon="!" accent="bg-amber-50 text-amber-600"
          sub={`${metrics.suspicious} suspicious · ${metrics.spam} spam`}
          onClick={() => onOpenInbox({ status: "pending_review" })} />
        <Kpi label="Potential deal value" icon="$" accent="bg-indigo-50 text-indigo-600"
          value={value.length ? value[0] : "–"}
          sub={<span title={metrics.definitions.potential_value}>
            {value.length > 1 ? `+ ${value.slice(1).join(" + ")} · ` : ""}
            {metrics.potential_value.deals_counted} deals with stated pay
            {metrics.potential_value.deals_without_amount ? ` · ${metrics.potential_value.deals_without_amount} without` : ""}
          </span>} />
        <Kpi label="Drafts awaiting approval" value={metrics.drafts_awaiting_approval} icon="✎" accent="bg-sky-50 text-sky-600"
          sub={`${metrics.status_counts.approved} approved · ${metrics.status_counts.rejected} rejected`}
          onClick={() => onOpenInbox({ status: "pending_review" })} />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Inbox breakdown" className="lg:col-span-3">
          <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100" role="img" aria-label="Triage breakdown">
            {TRIAGE_ORDER.map((t) => {
              const n = metrics.triage_counts[t] ?? 0;
              return n ? <div key={t} className={TONE_CLASSES[TRIAGE_META[t].tone].bar} style={{ width: `${(n / total) * 100}%` }} /> : null;
            })}
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            {TRIAGE_ORDER.map((t) => (
              <button key={t} onClick={() => onOpenInbox({ triage: t })}
                className="flex items-center justify-between rounded-lg px-2 py-1.5 text-sm hover:bg-slate-50">
                <span className="flex items-center gap-2 text-slate-600">
                  <span className={cx("size-2.5 rounded-sm", TONE_CLASSES[TRIAGE_META[t].tone].bar)} />{TRIAGE_META[t].label}
                </span>
                <span className="font-semibold tabular-nums">{metrics.triage_counts[t] ?? 0}</span>
              </button>
            ))}
          </div>
          <h4 className="mt-6 mb-3 text-xs font-medium uppercase tracking-wide text-slate-500">Priority</h4>
          <div className="space-y-2.5">
            {PRIORITIES.map((p) => {
              const n = metrics.priority_counts[p];
              return (
                <button key={p} onClick={() => onOpenInbox({ priority: p })} className="grid w-full grid-cols-[150px_1fr_32px] items-center gap-3 text-sm hover:opacity-80">
                  <span className="text-left"><Badge tone={PRIORITY_META[p].tone}>{p}</Badge> <span className="text-xs text-slate-500">{PRIORITY_META[p].label}</span></span>
                  <Bar value={(n / total) * 100} tone={PRIORITY_META[p].tone} className="h-2" />
                  <span className="text-right font-semibold tabular-nums">{n}</span>
                </button>
              );
            })}
          </div>
        </Card>

        <Card title="Scam alerts" className="lg:col-span-2"
          action={<Badge tone={alerts.length ? "rose" : "emerald"}>{alerts.length} open</Badge>}>
          {alerts.length === 0 ? <p className="text-sm text-slate-500">No suspicious emails waiting for review.</p> : (
            <ul className="divide-y divide-slate-100">
              {alerts.map((r) => (
                <li key={r.id}>
                  <button onClick={() => onOpen(r.id)} className="flex w-full items-start justify-between gap-3 py-2.5 text-left hover:bg-slate-50">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800">{r.subject ?? "(no subject)"}</p>
                      <p className="truncate text-xs text-slate-500">{r.analysis.risk.flags.slice(0, 2).map((f) => f.explanation).join(" · ")}</p>
                    </div>
                    <Badge tone="rose">{r.analysis.risk.score}</Badge>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-slate-400">Warning signs, not proof. DealPilot never marks an email as confirmed fraud.</p>
        </Card>
      </div>

      <Card title="Top opportunities" padded={false}
        action={<Button size="sm" variant="ghost" onClick={() => onOpenInbox()}>View inbox →</Button>}>
        {top.length === 0 ? <p className="p-4 text-sm text-slate-500">No P1 or P2 opportunities yet.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                <tr><th className="px-4 py-2.5">Brand</th><th className="px-4 py-2.5">Deal</th><th className="hidden px-4 py-2.5 md:table-cell">Next step</th><th className="px-4 py-2.5 text-right">Score</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {top.map((r) => {
                  const a = r.analysis;
                  return (
                    <tr key={r.id} onClick={() => onOpen(r.id)} className="cursor-pointer hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-800">{a.deal.brand_name ?? "Unknown brand"}</div>
                        <div className="text-xs text-slate-500"><Badge tone={PRIORITY_META[a.opportunity.priority].tone}>{a.opportunity.priority}</Badge></div>
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        <div className="font-medium tabular-nums text-slate-800">{a.deal.budget_amount != null ? formatMoney(a.deal.budget_amount, a.deal.currency) : "Not stated"}</div>
                        <div className="text-xs">{a.deal.deliverables.join(", ") || "Deliverables not stated"}</div>
                      </td>
                      <td className="hidden px-4 py-3 text-slate-600 md:table-cell">{a.opportunity.next_step}</td>
                      <td className="px-4 py-3 text-right"><span className={cx("text-base font-semibold tabular-nums", TONE_CLASSES[scoreTone(a.opportunity.score)].text)}>{a.opportunity.score}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="text-xs text-slate-400">All figures are computed from stored emails. Deal value only adds compensation stated in the emails, per currency, and is not a forecast. Scores are internal DealPilot scores, not official OVO Arena scores.</p>
    </div>
  );
}
