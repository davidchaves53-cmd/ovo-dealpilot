import { useEffect, useState } from "react";
import { api } from "../api";
import { PRIORITY_META, TONE_CLASSES, TRIAGE_META, formatMoney, pretty, riskTone, scoreTone } from "../lib";
import type { Decision, Record_ } from "../types";
import { Badge, Bar, Card, ScoreRing, cx } from "./ui";

const TABS = ["Summary", "AI reasoning", "Deal", "Fraud risk", "Checks"] as const;
type Tab = (typeof TABS)[number];

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="grid grid-cols-3 gap-3 py-2 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className={cx("col-span-2", value ? "text-slate-800" : "italic text-slate-400")}>{value || "not stated"}</dd>
    </div>
  );
}

export default function EmailDetail({ record }: { record: Record_ }) {
  const [tab, setTab] = useState<Tab>("Summary");
  const [history, setHistory] = useState<Decision[] | null>(null);
  useEffect(() => {
    if (tab !== "Checks") return;
    api.history(record.id).then(setHistory).catch(() => setHistory(null));
  }, [tab, record.id, record.status]);
  const a = record.analysis;
  const t = TRIAGE_META[a.triage];
  const o = a.opportunity;
  const d = a.deal;

  return (
    <div className="space-y-4">
      {/* verdict header */}
      <div className={cx("rounded-xl border bg-white p-4 shadow-sm", a.triage === "suspicious_possible_scam" ? "border-rose-200" : "border-slate-200")}>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={t.tone} dot>{t.label}</Badge>
          <Badge tone={PRIORITY_META[o.priority].tone}>{o.priority} · {PRIORITY_META[o.priority].label}</Badge>
          {record.status !== "pending_review" && <Badge tone={record.status === "approved" ? "emerald" : "slate"}>{pretty(record.status)}</Badge>}
          {a.needs_human_review && <Badge tone="amber">Human review</Badge>}
          {a.analysis_mode === "rules_fallback" && <Badge tone="rose">AI unavailable: rules-only result</Badge>}
          {a.analysis_mode === "rules_plus_llm" && <Badge tone="indigo">AI-assisted</Badge>}
        </div>
        <h2 className="mt-3 text-lg font-semibold text-slate-900">{record.subject ?? "(no subject)"}</h2>
        <p className="text-sm text-slate-500">{record.sender ?? "Unknown sender"}</p>
        <p className="mt-3 text-sm font-medium text-slate-700">{a.recommended_action}</p>

        <div className="mt-4 grid grid-cols-3 gap-2 sm:gap-3">
          <div className="flex flex-col items-center gap-1.5 rounded-lg bg-slate-50 p-3 text-center">
            <ScoreRing value={o.score} tone={scoreTone(o.score)} size={56} label="Opportunity" />
            <p className="text-xs font-medium text-slate-700">Opportunity</p>
            <p className="text-[11px] text-slate-500">value {o.value_score} × risk {o.risk_multiplier.toFixed(2)}</p>
          </div>
          <div className="flex flex-col items-center gap-1.5 rounded-lg bg-slate-50 p-3 text-center">
            <ScoreRing value={a.risk.score} tone={riskTone(a.risk.level)} size={56} label="Scam risk" />
            <p className="text-xs font-medium text-slate-700">Scam risk</p>
            <p className="text-[11px] capitalize text-slate-500">{a.risk.level}</p>
          </div>
          <div className="flex flex-col items-center gap-1.5 rounded-lg bg-slate-50 p-3 text-center">
            <div className="grid h-14 place-items-center text-lg font-semibold tabular-nums text-slate-900">
              {d.budget_amount != null ? formatMoney(d.budget_amount, d.currency) : "–"}
            </div>
            <p className="text-xs font-medium text-slate-700">Deal value</p>
            <p className="text-[11px] text-slate-500">{d.budget_candidates.length ? "conflicting amounts" : d.budget_amount != null ? "stated in email" : "not stated"}</p>
          </div>
        </div>
      </div>

      {/* tabs */}
      <div className="-mx-1 overflow-x-auto">
        <nav className="flex gap-1 px-1" role="tablist">
          {TABS.map((name) => (
            <button key={name} role="tab" aria-selected={tab === name} onClick={() => setTab(name)}
              className={cx("whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition",
                tab === name ? "bg-white text-indigo-700 shadow-sm ring-1 ring-slate-200" : "text-slate-500 hover:text-slate-800")}>
              {name}
              {name === "Fraud risk" && a.risk.flags.length > 0 && <span className="ml-1.5 text-xs text-rose-500">{a.risk.flags.length}</span>}
              {name === "Checks" && a.quality_checks.some((q) => !q.passed) && <span className="ml-1.5 text-xs text-rose-500">!</span>}
            </button>
          ))}
        </nav>
      </div>

      {tab === "Summary" && (
        <div className="space-y-4">
          {a.needs_human_review && (
            <Card title="Why a human should look at this" className="border-amber-200">
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">{a.review_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </Card>
          )}
          <Card title="Opportunity evaluation" action={<span className="text-xs text-slate-400">{Math.round(o.coverage * 100)}% of weight scored</span>}>
            <p className="mb-4 text-sm font-medium text-slate-800">{o.next_step}</p>
            <ul className="space-y-3">
              {o.factors.map((f) => (
                <li key={f.name} className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 sm:grid-cols-[180px_1fr_40px]">
                  <span className="text-sm font-medium capitalize text-slate-700">{pretty(f.name)} <span className="text-xs font-normal text-slate-400">w{f.weight}</span></span>
                  <span className="order-3 col-span-2 sm:order-none sm:col-span-1 sm:self-center">
                    {f.status === "scored" ? <Bar value={f.score ?? 0} tone={scoreTone(f.score ?? 0)} /> :
                      <span className="rounded-full border border-dashed border-slate-300 px-2 py-0.5 text-xs text-slate-400">unknown</span>}
                  </span>
                  <span className="text-right text-sm font-semibold tabular-nums">{f.status === "scored" ? f.score : "–"}</span>
                  <span className="order-4 col-span-2 text-xs text-slate-500 sm:col-span-3">{f.explanation}</span>
                </li>
              ))}
            </ul>
            {o.caps_applied.map((c) => <p key={c} className="mt-3 text-xs text-amber-700">{c}</p>)}
            <p className="mt-3 text-xs text-slate-400">{o.note}</p>
          </Card>
          <Card title="Original email">
            <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-700">{record.body}</pre>
          </Card>
        </div>
      )}

      {tab === "AI reasoning" && (
        <Card title="Why DealPilot classified it this way">
          <p className="mb-3 text-sm text-slate-600">
            <span className="font-medium text-slate-800">{pretty(a.classification.label)}</span> · confidence {Math.round(a.classification.confidence * 100)}%
            <span className="block text-xs text-slate-400">{a.classification.confidence_method}</span>
          </p>
          <h4 className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Evidence quoted from the email</h4>
          {a.classification.evidence.length === 0 ? <p className="text-sm text-slate-500">No direct quotes.</p> : (
            <ul className="space-y-2">
              {a.classification.evidence.map((e, i) => (
                <li key={i} className="rounded-lg border-l-4 border-indigo-400 bg-indigo-50/50 px-3 py-2 text-sm">
                  <span className="mr-2 text-[11px] font-semibold uppercase tracking-wide text-indigo-600">{pretty(e.signal)}</span>
                  <span className="text-slate-700">“{e.quote}”</span>
                </li>
              ))}
            </ul>
          )}
          <h4 className="mt-4 mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Reasons</h4>
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">{a.classification.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          {a.missing_info.length > 0 && (
            <>
              <h4 className="mt-4 mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Missing information</h4>
              <div className="flex flex-wrap gap-1.5">{a.missing_info.map((m) => <Badge key={m} tone="amber">{m}</Badge>)}</div>
            </>
          )}
          <p className="mt-4 text-xs text-slate-400">Intent: {pretty(a.intent)} · {a.total_ms.toFixed(1)} ms · {a.llm_calls} LLM call{a.llm_calls === 1 ? "" : "s"} · {a.llm_status}</p>
        </Card>
      )}

      {tab === "Deal" && (
        <Card title="Extracted deal details">
          <dl className="divide-y divide-slate-100">
            <Row label="Brand" value={d.brand_name && `${d.brand_name}${d.brand_source === "sender_domain" ? " (from sender domain)" : ""}`} />
            <Row label="Campaign" value={d.campaign_description} />
            <Row label="Compensation" value={d.budget_text && `${d.budget_text}${d.currency ? ` (${d.currency})` : ""}`} />
            <Row label="Deliverables" value={d.deliverables.join(", ")} />
            <Row label="Platforms" value={d.platforms.join(", ")} />
            <Row label="Deadlines" value={d.deadlines.join(" · ")} />
            <Row label="Usage rights" value={d.usage_rights} />
            <Row label="Creator requirements" value={d.creator_requirements.join(" · ")} />
            <Row label="Contact" value={[d.contact_name, d.contact_email].filter(Boolean).join(" · ")} />
          </dl>
          <p className="mt-3 text-xs text-slate-400">Only facts found in the email. Missing values stay empty; nothing is guessed.</p>
        </Card>
      )}

      {tab === "Fraud risk" && (
        <Card title="Fraud-risk assessment" action={<Badge tone={riskTone(a.risk.level)}>{a.risk.level} · {a.risk.score}/100</Badge>}>
          <p className="text-sm font-medium text-slate-800">{a.risk.verdict}</p>
          <p className="mt-1 text-xs text-slate-500">{a.risk.statement} Thresholds: review {a.risk.thresholds.review_at} · suspicious {a.risk.thresholds.suspicious_at} · high {a.risk.thresholds.high_at}.</p>
          {a.risk.flags.length === 0 ? <p className="mt-4 text-sm text-slate-500">No warning signs found.</p> : (
            <ul className="mt-4 divide-y divide-slate-100">
              {a.risk.flags.map((f, i) => (
                <li key={`${f.rule}-${i}`} className="flex gap-3 py-2.5">
                  <span className="w-10 shrink-0 text-sm font-bold tabular-nums text-rose-600">+{f.points}</span>
                  <div className="min-w-0 text-sm">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={f.severity === "strong" ? "rose" : f.severity === "medium" ? "amber" : "slate"}>{f.severity}</Badge>
                      <span className="text-xs uppercase tracking-wide text-slate-400">{pretty(f.category)}</span>
                      {f.source === "ai" && <Badge tone="indigo">AI</Badge>}
                    </div>
                    <p className="mt-1 text-slate-800">{f.explanation}</p>
                    {f.evidence && <code className="mt-0.5 block truncate text-xs text-slate-500">{f.evidence}</code>}
                  </div>
                </li>
              ))}
            </ul>
          )}
          {a.risk.links.length > 0 && (
            <>
              <h4 className="mt-4 mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Links (never opened)</h4>
              <ul className="space-y-2">
                {a.risk.links.map((l) => (
                  <li key={l.url} className="rounded-lg bg-slate-50 p-2 text-sm">
                    <code className="break-all text-slate-700">{l.url}</code>
                    <div className="mt-1 flex flex-wrap gap-1">{l.issues.length ? l.issues.map((i) => <Badge key={i} tone="rose">{i}</Badge>) : <span className="text-xs text-slate-400">no issues found</span>}</div>
                  </li>
                ))}
              </ul>
            </>
          )}
          {a.risk.protections_applied.length > 0 && (
            <details className="mt-4 text-sm text-slate-600">
              <summary className="cursor-pointer text-xs font-medium text-slate-500">False-positive protections applied ({a.risk.protections_applied.length})</summary>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">{a.risk.protections_applied.map((p) => <li key={p}>{p}</li>)}</ul>
            </details>
          )}
        </Card>
      )}

      {tab === "Checks" && (
        <Card title="Quality checks">
          <ul className="divide-y divide-slate-100">
            {a.quality_checks.map((q) => (
              <li key={q.check} className="flex items-start gap-3 py-2.5 text-sm">
                <span className={cx("mt-0.5 grid size-5 shrink-0 place-items-center rounded-full text-xs font-bold text-white", q.passed ? "bg-emerald-500" : "bg-rose-500")}>{q.passed ? "✓" : "✕"}</span>
                <div><p className="font-medium capitalize text-slate-800">{pretty(q.check)}</p><p className="text-slate-500">{q.detail}</p></div>
              </li>
            ))}
          </ul>
          <h4 className="mt-4 mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Decision history</h4>
          {history === null ? <p className="text-sm text-slate-400">Loading…</p> : history.length === 0 ? (
            <p className="text-sm text-slate-500">No decisions yet.</p>
          ) : (
            <ul className="space-y-1 text-sm text-slate-700">
              {history.map((h) => (
                <li key={h.id}><span className="font-medium capitalize">{h.action}</span>{h.draft_id ? ` (draft #${h.draft_id})` : ""}: {pretty(h.status_before)} → {pretty(h.status_after)} <span className="text-xs text-slate-400">{new Date(h.created_at).toLocaleString()}</span></li>
              ))}
            </ul>
          )}
          <h4 className="mt-4 mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Processing time by stage</h4>
          <div className="flex flex-wrap gap-1.5">
            {a.timings.map((s) => <span key={s.stage} className={cx("rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600", TONE_CLASSES.slate.text)}>{pretty(s.stage)} {s.ms.toFixed(2)} ms</span>)}
          </div>
        </Card>
      )}
    </div>
  );
}
