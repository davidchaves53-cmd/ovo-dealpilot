// Mirrors backend/schemas.py. Keep in sync if the backend models change.

export type Category =
  | "high_value_opportunity"
  | "potential_deal"
  | "low_value"
  | "spam"
  | "scam";

export type ReviewStatus = "pending_review" | "approved" | "rejected";

export interface Evidence {
  signal: string;
  quote: string;
}

export interface RiskFlag {
  rule: string;
  points: number;
  explanation: string;
  evidence: string | null;
  category: string;
  severity: "strong" | "medium" | "weak";
  source: "rule" | "ai";
}

export interface LinkInfo {
  url: string;
  domain: string | null;
  issues: string[];
  opened: boolean;
}

export interface RiskResult {
  score: number;
  level: string;
  verdict: string;
  flags: RiskFlag[];
  strong_indicators: number;
  links: LinkInfo[];
  protections_applied: string[];
  needs_review: boolean;
  review_reasons: string[];
  thresholds: Record<string, number>;
  statement: string;
}

export interface RiskConfig {
  review_at: number;
  suspicious_at: number;
  high_at: number;
  trusted_domains: string[];
  dampen_weak_signals: boolean;
}

export interface QualityCheck {
  check: string;
  passed: boolean;
  detail: string;
}

export type Triage =
  | "legitimate_opportunity"
  | "spam"
  | "suspicious_possible_scam"
  | "uncertain_needs_review";

export interface Analysis {
  email_id: string;
  triage: Triage;
  intent: string;
  is_brand_deal: boolean;
  classification: {
    label: Category;
    confidence: number;
    confidence_method: string;
    reasons: string[];
    evidence: Evidence[];
  };
  deal: {
    brand_name: string | null;
    brand_source: "email_text" | "sender_domain" | null;
    campaign_type: string | null;
    campaign_description: string | null;
    platforms: string[];
    deadlines: string[];
    creator_requirements: string[];
    budget_text: string | null;
    budget_amount: number | null;
    currency: string | null;
    budget_candidates: string[];
    deliverables: string[];
    timeline: string | null;
    usage_rights: string | null;
    contact_name: string | null;
    contact_email: string | null;
  };
  risk: RiskResult;
  opportunity: Evaluation;
  missing_info: string[];
  needs_human_review: boolean;
  review_reasons: string[];
  recommended_action: string;
  reply: { response_type: string; subject: string; body: string };
  quality_checks: QualityCheck[];
  timings: { stage: string; ms: number }[];
  total_ms: number;
  llm_calls: number;
  llm_status: string;
  analysis_mode: "rules_only" | "rules_plus_llm" | "rules_fallback";
}

export interface Decision {
  id: number;
  analysis_id: number;
  action: "approve" | "reject" | "reopen";
  draft_id: number | null;
  status_before: string;
  status_after: string;
  created_at: string;
}

export interface FactorScore {
  name: string;
  status: "scored" | "unknown";
  score: number | null;
  weight: number;
  contribution: number;
  explanation: string;
}

export type Priority = "P1" | "P2" | "P3" | "P4";

export interface Evaluation {
  score: number;
  band: string;
  value_score: number;
  risk_score: number;
  risk_multiplier: number;
  coverage: number;
  priority: Priority;
  priority_label: string;
  next_step: string;
  factors: FactorScore[];
  breakdown: Record<string, number>;
  explanation: string[];
  caps_applied: string[];
  note: string;
}

export interface ScoringWeights {
  compensation: number;
  creator_fit: number;
  campaign_requirements: number;
  deadline_feasibility: number;
  brand_credibility: number;
  completeness: number;
}

export interface CreatorProfile {
  display_name: string | null;
  platforms: string[];
  niches: string[];
  min_rate: number | null;
  currency: string;
  excluded_keywords: string[];
}

export type Tone = "professional" | "friendly" | "concise";

export interface ScoringConfig {
  weights: ScoringWeights;
  creator: CreatorProfile;
  risk: RiskConfig;
  reply: { tone: Tone };
}

export interface Draft {
  id: number;
  analysis_id: number;
  version: number;
  response_type: string;
  tone: Tone;
  subject: string;
  body: string;
  source: "template" | "llm" | "edited";
  checks: QualityCheck[];
  notes: string[];
  status: "draft" | "approved" | "superseded";
  created_at: string;
  updated_at: string;
  placeholders: string[];
}

export interface DraftsResponse {
  drafts: Draft[];
  allowed_types: string[];
  tones: Tone[];
}

export interface Record_ {
  id: number;
  email_id: string;
  created_at: string;
  sender: string | null;
  subject: string | null;
  body: string;
  status: ReviewStatus;
  final_subject: string | null;
  final_body: string | null;
  reviewed_at: string | null;
  analysis: Analysis;
  duplicate_of?: number | null;
}

export interface Metrics {
  total_processed: number;
  legitimate: number;
  needs_review: number;
  suspicious: number;
  spam: number;
  drafts_awaiting_approval: number;
  potential_value: {
    by_currency: Record<string, number>;
    deals_counted: number;
    deals_without_amount: number;
  };
  triage_counts: Partial<Record<Triage, number>>;
  priority_counts: Record<Priority, number>;
  status_counts: Record<ReviewStatus, number>;
  avg_processing_ms: number;
  definitions: Record<string, string>;
}
