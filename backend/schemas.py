"""Data models for OVO DealPilot.

PROVISIONAL: the category labels and fields below come from our own playbook, because the
official starter kit had not been released when this was written. When the starter kit
arrives, change the labels in `Category` and the mapping in `core.to_arena_record` to match it.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from scoring import Evaluation


class Category(str, Enum):
    HIGH_VALUE = "high_value_opportunity"
    POTENTIAL_DEAL = "potential_deal"
    LOW_VALUE = "low_value"
    SPAM = "spam"
    SCAM = "scam"


class Triage(str, Enum):
    """Headline decision shown to the talent manager. Risk signals are indicators, not proof."""
    LEGITIMATE = "legitimate_opportunity"
    SPAM = "spam"
    SUSPICIOUS = "suspicious_possible_scam"
    UNCERTAIN = "uncertain_needs_review"


class ResponseType(str, Enum):
    INTERESTED = "interested"
    REQUEST_DETAILS = "request_details"
    COUNTEROFFER = "counteroffer"
    VERIFY = "verify_before_proceeding"
    DECLINE = "polite_decline"
    NO_REPLY = "no_reply"


class EmailInput(BaseModel):
    email_id: str = "email_1"
    sender: Optional[str] = None
    subject: Optional[str] = None
    body: str


class DealDetails(BaseModel):
    """Only facts found in the email. Anything not present stays None or empty.
    If the email states conflicting amounts, budget_amount stays None (we don't pick one)."""

    brand_name: Optional[str] = None
    brand_source: Optional[str] = None  # "email_text" | "sender_domain"
    campaign_type: Optional[str] = None
    campaign_description: Optional[str] = None
    platforms: list[str] = Field(default_factory=list)
    deadlines: list[str] = Field(default_factory=list)
    creator_requirements: list[str] = Field(default_factory=list)
    budget_text: Optional[str] = None
    budget_amount: Optional[float] = None
    currency: Optional[str] = None
    budget_candidates: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    timeline: Optional[str] = None
    usage_rights: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None


class RiskFlag(BaseModel):
    rule: str
    points: int
    explanation: str
    evidence: Optional[str] = None
    category: str = "other"
    severity: str = "weak"  # strong | medium | weak
    source: str = "rule"    # rule | ai


class LinkInfo(BaseModel):
    url: str
    domain: Optional[str] = None
    issues: list[str] = Field(default_factory=list)
    opened: bool = False  # links are only parsed as text, never fetched


class RiskResult(BaseModel):
    score: int = Field(ge=0, le=100)
    level: str  # low | medium | high | critical
    verdict: str = ""
    flags: list[RiskFlag] = Field(default_factory=list)
    strong_indicators: int = 0
    links: list[LinkInfo] = Field(default_factory=list)
    protections_applied: list[str] = Field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    thresholds: dict[str, int] = Field(default_factory=dict)
    statement: str = ("Risk indicators are warning signs, not proof. DealPilot never marks "
                      "an email as confirmed fraud.")


class Evidence(BaseModel):
    signal: str
    quote: str


class Classification(BaseModel):
    label: Category
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_method: str = (
        "heuristic: 0.5 + 0.1 per supporting signal - 0.1 per conflicting signal, "
        "clamped to 0.35-0.95; not statistically calibrated"
    )
    reasons: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class QualityCheck(BaseModel):
    check: str
    passed: bool
    detail: str


class StageTiming(BaseModel):
    stage: str
    ms: float


class ReplyDraft(BaseModel):
    response_type: ResponseType
    subject: str
    body: str


class Analysis(BaseModel):
    email_id: str
    triage: Triage
    intent: str
    is_brand_deal: bool
    classification: Classification
    deal: DealDetails
    risk: RiskResult
    opportunity: Evaluation
    warnings: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    needs_human_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    recommended_action: str
    reply: ReplyDraft
    quality_checks: list[QualityCheck] = Field(default_factory=list)
    timings: list[StageTiming] = Field(default_factory=list)
    total_ms: float = 0.0
    llm_calls: int = 0
    llm_status: str = "rules only"
    # rules_only: no AI configured · rules_plus_llm: AI assisted · rules_fallback: AI failed,
    # result is rules-only and flagged for human review
    analysis_mode: str = "rules_only"
