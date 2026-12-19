import { useState } from "react";
import { DEMOS } from "../demos";
import { Button, Field, Spinner, inputClass } from "./ui";

export default function Compose({ onClose, onSubmit, busy }: {
  onClose: () => void;
  onSubmit: (email: { sender?: string; subject?: string; body: string }) => void;
  busy: boolean;
}) {
  const [draft, setDraft] = useState({ sender: "", subject: "", body: "" });
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-slate-900/40 p-0 backdrop-blur-sm sm:items-center sm:p-6"
      role="dialog" aria-modal="true" aria-label="Analyze an email" onClick={onClose}>
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Analyze a brand email</h2>
            <p className="text-sm text-slate-500">Paste an email, or start from a fictional example.</p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600" aria-label="Close">✕</button>
        </div>
        <div className="mb-4 flex flex-wrap gap-1.5">
          {DEMOS.map((d) => (
            <button key={d.label} onClick={() => setDraft({ sender: d.sender, subject: d.subject, body: d.body })}
              className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-indigo-50 hover:text-indigo-700">
              {d.label}
            </button>
          ))}
        </div>
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="From"><input className={inputClass} placeholder="sender@brand.example.com" value={draft.sender} onChange={(e) => setDraft({ ...draft, sender: e.target.value })} /></Field>
            <Field label="Subject"><input className={inputClass} value={draft.subject} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} /></Field>
          </div>
          <Field label="Email body">
            <textarea rows={12} className={`${inputClass} resize-y leading-relaxed`} placeholder="Paste the brand email here" value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
          </Field>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy || !draft.body.trim()}
            onClick={() => onSubmit({ sender: draft.sender || undefined, subject: draft.subject || undefined, body: draft.body })}>
            {busy && <Spinner />}Analyze email
          </Button>
        </div>
      </div>
    </div>
  );
}
