import type { Decision, Draft, DraftsResponse, Metrics, Record_, ScoringConfig, Tone } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),
  list: () => request<Record_[]>("/api/analyses"),
  metrics: () => request<Metrics>("/api/metrics"),
  seed: () => request<{ added: number; skipped: number; note: string }>("/api/demo/seed", { method: "POST" }),
  analyze: (email: { sender?: string; subject?: string; body: string }) =>
    request<Record_>("/api/analyze", { method: "POST", body: JSON.stringify(email) }),
  approve: (id: number, subject: string, body: string) =>
    request<Record_>(`/api/analyses/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ subject, body }),
    }),
  history: (id: number) => request<Decision[]>(`/api/analyses/${id}/history`),
  reopen: (id: number) => request<Record_>(`/api/analyses/${id}/reopen`, { method: "POST" }),
  reject: (id: number) => request<Record_>(`/api/analyses/${id}/reject`, { method: "POST" }),
  drafts: (analysisId: number) => request<DraftsResponse>(`/api/analyses/${analysisId}/drafts`),
  regenerate: (analysisId: number, opts: { response_type?: string; tone?: Tone; use_llm?: boolean }) =>
    request<Draft>(`/api/analyses/${analysisId}/drafts`, { method: "POST", body: JSON.stringify(opts) }),
  editDraft: (id: number, subject: string, body: string) =>
    request<Draft>(`/api/drafts/${id}`, { method: "PUT", body: JSON.stringify({ subject, body }) }),
  approveDraft: (id: number) =>
    request<{ draft: Draft; analysis: Record_; note: string }>(`/api/drafts/${id}/approve`, { method: "POST" }),
  getSettings: () => request<ScoringConfig>("/api/settings"),
  saveSettings: (config: ScoringConfig) =>
    request<{ settings: ScoringConfig; rescored: number }>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(config),
    }),
  exportArena: () => request<{
    official_format: boolean; status: string; records: unknown[];
    validation: { ok: boolean; problems: string[] };
  }>("/api/arena/export"),
};
