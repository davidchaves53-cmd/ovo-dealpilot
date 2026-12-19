import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { pretty } from "../lib";
import type { Draft, DraftsResponse, Record_, Tone } from "../types";
import { Alert, Badge, Button, Card, Field, Skeleton, Spinner, cx, inputClass } from "./ui";

const TYPE_LABELS: Record<string, string> = {
  interested: "Positive initial response",
  request_details: "Request more information",
  counteroffer: "Negotiation / counteroffer",
  polite_decline: "Polite rejection",
  verify_before_proceeding: "Suspicious: ask for verification",
  no_reply: "No reply (spam)",
};

export default function ReplyEditor({ record, onChanged, onNotice, onError }: {
  record: Record_;
  onChanged: () => Promise<void>;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [data, setData] = useState<DraftsResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [rtype, setRtype] = useState("");
  const [tone, setTone] = useState<Tone>("professional");
  const [useLlm, setUseLlm] = useState(true);
  const [busy, setBusy] = useState<null | "regen" | "save" | "approve">(null);

  const current: Draft | undefined = data?.drafts.find((d) => d.id === currentId);
  const dirty = !!current && (subject !== current.subject || body !== current.body);
  const locked = !!current && current.status !== "draft";

  const pick = (d: Draft) => {
    setCurrentId(d.id); setSubject(d.subject); setBody(d.body); setRtype(d.response_type); setTone(d.tone);
  };

  const load = useCallback(async (selectId?: number) => {
    try {
      const res = await api.drafts(record.id);
      setData(res); setLoadError(null);
      const d = res.drafts.find((x) => x.id === selectId) ?? res.drafts.find((x) => x.status === "approved") ?? res.drafts[0];
      if (d) pick(d);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : String(e));
    }
  }, [record.id]);

  // Reload when the decision changes (approve, reject or reopen elsewhere in the UI).
  useEffect(() => { void load(); }, [load, record.status]);

  async function run<T>(kind: "regen" | "save" | "approve", fn: () => Promise<T>) {
    setBusy(kind);
    try { return await fn(); }
    catch (e) { onError(e instanceof Error ? e.message : String(e)); return undefined; }
    finally { setBusy(null); }
  }

  async function regenerate() {
    const d = await run("regen", () => api.regenerate(record.id, { response_type: rtype, tone, use_llm: useLlm }));
    if (d) { await load(d.id); onNotice(`Draft v${d.version} created (${d.source}).${d.notes.length ? " " + d.notes.join(" ") : ""}`); }
  }
  async function save() {
    if (!current) return;
    const d = await run("save", () => api.editDraft(current.id, subject, body));
    if (d) { await load(d.id); onNotice(`Saved edits to v${d.version}.`); }
  }
  async function approve() {
    if (!current) return;
    const res = await run("approve", async () => {
      if (dirty) await api.editDraft(current.id, subject, body);
      return api.approveDraft(current.id);
    });
    if (res) { await load(current.id); await onChanged(); onNotice(res.note); }
  }

  if (loadError) return <Card title="Response"><Alert tone="error">Couldn't load drafts: {loadError}</Alert></Card>;
  if (!data || !current) {
    return <Card title="Response"><div className="space-y-3"><Skeleton className="h-9" /><Skeleton className="h-9" /><Skeleton className="h-48" /></div></Card>;
  }

  const isNoReply = current.response_type === "no_reply";
  const failed = current.checks.filter((c) => !c.passed);

  return (
    <Card title="AI response draft" action={<span className="text-xs text-slate-400">{data.drafts.length} version{data.drafts.length === 1 ? "" : "s"}</span>}>
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Response type">
            <select className={inputClass} value={rtype} onChange={(e) => setRtype(e.target.value)}>
              {data.allowed_types.map((t) => <option key={t} value={t}>{TYPE_LABELS[t] ?? pretty(t)}</option>)}
            </select>
          </Field>
          <Field label="Tone">
            <select className={inputClass} value={tone} onChange={(e) => setTone(e.target.value as Tone)}>
              {data.tones.map((t) => <option key={t} value={t}>{t[0].toUpperCase() + t.slice(1)}</option>)}
            </select>
          </Field>
        </div>
        <div className="flex items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input type="checkbox" className="size-4 rounded border-slate-300 text-indigo-600" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
            AI rewrite if configured
          </label>
          <Button size="sm" onClick={regenerate} disabled={!!busy || record.status !== "pending_review"}
            title={record.status !== "pending_review" ? "Reopen the email to create new drafts" : undefined}>{busy === "regen" ? <Spinner /> : "↻"} Regenerate</Button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-3">
          {data.drafts.map((d) => (
            <button key={d.id} onClick={() => pick(d)} title={`${pretty(d.response_type)} · ${d.tone} · ${d.source}`}
              className={cx("rounded-md px-2 py-1 text-xs font-medium ring-1 ring-inset transition",
                d.id === currentId ? "bg-indigo-600 text-white ring-indigo-600" : "bg-white text-slate-600 ring-slate-200 hover:bg-slate-50",
                d.status === "superseded" && d.id !== currentId && "opacity-50")}>
              v{d.version}{d.status === "approved" ? " ✓" : ""}
            </button>
          ))}
          <span className="ml-auto flex items-center gap-1.5">
            <Badge tone="slate">{current.source}</Badge>
            {current.status !== "draft" && <Badge tone={current.status === "approved" ? "emerald" : "slate"}>{current.status}</Badge>}
          </span>
        </div>

        {isNoReply ? (
          <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">{current.body}</p>
        ) : (
          <>
            <Field label="Subject"><input className={inputClass} value={subject} disabled={locked} onChange={(e) => setSubject(e.target.value)} /></Field>
            <Field label="Message">
              <textarea rows={12} className={cx(inputClass, "resize-y leading-relaxed")} value={body} disabled={locked} onChange={(e) => setBody(e.target.value)} />
            </Field>
          </>
        )}

        {current.placeholders.length > 0 && !dirty && <Alert tone="warn">Fill in {current.placeholders.join(", ")} before approving.</Alert>}
        {dirty && <p className="text-xs text-slate-500">Unsaved edits. Checks run again when you save or approve.</p>}
        {!dirty && failed.length > 0 && (
          <ul className="space-y-1">
            {failed.map((c) => <li key={c.check} className="text-xs text-rose-700"><span className="font-semibold capitalize">✕ {pretty(c.check)}:</span> {c.detail}</li>)}
          </ul>
        )}
        {!dirty && failed.length === 0 && !isNoReply && <p className="text-xs font-medium text-emerald-600">✓ All draft checks passed</p>}
        {current.notes.map((n) => <p key={n} className="text-xs text-slate-500">{n}</p>)}

        {!isNoReply && !locked && (
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={approve} disabled={!!busy || !body.trim() || !subject.trim()}>
              {busy === "approve" && <Spinner />}Approve draft
            </Button>
            <Button onClick={save} disabled={!!busy || !dirty}>{busy === "save" && <Spinner />}Save edits</Button>
          </div>
        )}
        {record.status !== "pending_review" && (
          <p className="text-xs text-slate-500">This email is {record.status}. Reopen it to change the decision or create new drafts.</p>
        )}
        <p className="text-xs text-slate-400">Approving saves the final text for you to send yourself. DealPilot never sends email.</p>
      </div>
    </Card>
  );
}
