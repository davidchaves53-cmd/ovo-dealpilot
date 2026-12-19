import { useEffect, useState } from "react";
import { api } from "../api";
import { Alert, Button, Card, Field, Skeleton, Spinner, inputClass } from "../components/ui";
import type { ScoringConfig, ScoringWeights, Tone } from "../types";

const WEIGHTS: Record<keyof ScoringWeights, string> = {
  compensation: "Compensation",
  creator_fit: "Creator fit",
  campaign_requirements: "Campaign requirements",
  deadline_feasibility: "Deadline feasibility",
  brand_credibility: "Brand credibility",
  completeness: "Completeness",
};
const toList = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

export default function SettingsPage({ onSaved }: { onSaved: (rescored: number) => Promise<void> }) {
  const [config, setConfig] = useState<ScoringConfig | null>(null);
  const [text, setText] = useState({ platforms: "", niches: "", excluded: "", trusted: "" });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getSettings().then((c) => {
      setConfig(c);
      setText({ platforms: c.creator.platforms.join(", "), niches: c.creator.niches.join(", "),
        excluded: c.creator.excluded_keywords.join(", "), trusted: c.risk.trusted_domains.join(", ") });
    }).catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  if (!config) {
    return error ? <Alert tone="error">Couldn't load settings: {error}</Alert> :
      <div className="grid gap-6 lg:grid-cols-2"><Skeleton className="h-80" /><Skeleton className="h-80" /></div>;
  }

  const total = Object.values(config.weights).reduce((a, b) => a + b, 0);
  const r = config.risk;
  const thresholdsOk = r.review_at < r.suspicious_at && r.suspicious_at < r.high_at;
  const set = (patch: Partial<ScoringConfig>) => setConfig({ ...config, ...patch });

  async function save() {
    if (!config) return;
    setSaving(true); setError(null);
    try {
      const res = await api.saveSettings({
        ...config,
        creator: { ...config.creator, platforms: toList(text.platforms), niches: toList(text.niches), excluded_keywords: toList(text.excluded) },
        risk: { ...config.risk, trusted_domains: toList(text.trusted) },
      });
      await onSaved(res.rescored);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Creator profile">
          <p className="mb-4 text-xs text-slate-500">Leave blank if unknown. Creator fit and counteroffer rates only use what you enter here.</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Your name (signs drafts)">
              <input className={inputClass} placeholder="Sam Rivera" value={config.creator.display_name ?? ""}
                onChange={(e) => set({ creator: { ...config.creator, display_name: e.target.value || null } })} />
            </Field>
            <Field label="Default reply tone">
              <select className={inputClass} value={config.reply.tone} onChange={(e) => set({ reply: { tone: e.target.value as Tone } })}>
                <option value="professional">Professional</option><option value="friendly">Friendly</option><option value="concise">Concise</option>
              </select>
            </Field>
            <Field label="Platforms" hint="Comma separated">
              <input className={inputClass} placeholder="Instagram, TikTok" value={text.platforms} onChange={(e) => setText({ ...text, platforms: e.target.value })} />
            </Field>
            <Field label="Niches / topics">
              <input className={inputClass} placeholder="skincare, fitness" value={text.niches} onChange={(e) => setText({ ...text, niches: e.target.value })} />
            </Field>
            <Field label="Minimum rate">
              <input type="number" min={0} className={inputClass} placeholder="e.g. 1500" value={config.creator.min_rate ?? ""}
                onChange={(e) => set({ creator: { ...config.creator, min_rate: e.target.value === "" ? null : Math.max(0, Number(e.target.value)) } })} />
            </Field>
            <Field label="Currency">
              <input className={inputClass} value={config.creator.currency} onChange={(e) => set({ creator: { ...config.creator, currency: e.target.value.toUpperCase() } })} />
            </Field>
          </div>
          <div className="mt-4">
            <Field label="Excluded topics" hint="Deals mentioning these get a creator-fit score of 0">
              <input className={inputClass} placeholder="gambling, vaping" value={text.excluded} onChange={(e) => setText({ ...text, excluded: e.target.value })} />
            </Field>
          </div>
        </Card>

        <div className="space-y-6">
          <Card title="Opportunity weights" action={<span className="text-xs text-slate-400">total {total}</span>}>
            <div className="grid gap-3 sm:grid-cols-3">
              {(Object.keys(WEIGHTS) as (keyof ScoringWeights)[]).map((k) => (
                <Field key={k} label={WEIGHTS[k]}>
                  <input type="number" min={0} className={inputClass} value={config.weights[k]}
                    onChange={(e) => set({ weights: { ...config.weights, [k]: Math.max(0, Number(e.target.value) || 0) } })} />
                </Field>
              ))}
            </div>
            <p className="mt-3 text-xs text-slate-400">Internal DealPilot scores, not official OVO Arena scores.</p>
          </Card>
          <Card title="Fraud-risk thresholds">
            <div className="grid gap-3 sm:grid-cols-3">
              {(["review_at", "suspicious_at", "high_at"] as const).map((k) => (
                <Field key={k} label={k === "review_at" ? "Human review at" : k === "suspicious_at" ? "Suspicious at" : "High risk at"}>
                  <input type="number" min={1} max={100} className={inputClass} value={r[k]}
                    onChange={(e) => set({ risk: { ...r, [k]: Number(e.target.value) || 0 } })} />
                </Field>
              ))}
            </div>
            {!thresholdsOk && <p className="mt-2 text-xs text-rose-600">Thresholds must increase from left to right.</p>}
            <div className="mt-4 space-y-3">
              <Field label="Trusted sender domains" hint="Identity checks are skipped for these">
                <input className={inputClass} placeholder="agency.example.com" value={text.trusted} onChange={(e) => setText({ ...text, trusted: e.target.value })} />
              </Field>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" className="size-4 rounded border-slate-300 text-indigo-600" checked={r.dampen_weak_signals}
                  onChange={(e) => set({ risk: { ...r, dampen_weak_signals: e.target.checked } })} />
                Halve weak signals when an email looks clearly legitimate
              </label>
            </div>
          </Card>
        </div>
      </div>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex items-center gap-3">
        <Button variant="primary" onClick={save} disabled={saving || total <= 0 || !thresholdsOk}>{saving && <Spinner />}Save and re-score inbox</Button>
        <span className="text-xs text-slate-500">Saving re-scores every stored email with the new settings.</span>
      </div>
    </div>
  );
}
