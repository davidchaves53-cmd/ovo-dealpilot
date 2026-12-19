"""Opportunity evaluation: explainable, configurable, internal scores (NOT official OVO Arena scores).

Two separate numbers:
  value_score        how good the deal is on its own terms (0-100), from six factors
  opportunity score  value_score after the scam-risk adjustment: value x (1 - risk/100)

Factors (each 0-100, combined with configurable weights):
  compensation, creator_fit, campaign_requirements, deadline_feasibility,
  brand_credibility, completeness
A factor that can't be judged from the email (or, for creator_fit, without a creator profile)
is marked "unknown" and left out; its weight is spread over the factors that were scored.
Nothing is guessed: no invented rates, preferences or dates.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, field_validator

FACTORS = ["compensation", "creator_fit", "campaign_requirements", "deadline_feasibility",
           "brand_credibility", "completeness"]
FREE_EMAIL_DOMAINS = {
    "freemail.example.com", "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "icloud.com",
    "proton.me", "protonmail.com", "mail.com", "gmx.com", "yandex.com",
}
NO_BUDGET_CAP = 55


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class ScoringWeights(BaseModel):
    compensation: float = Field(30, ge=0)
    creator_fit: float = Field(15, ge=0)
    campaign_requirements: float = Field(15, ge=0)
    deadline_feasibility: float = Field(10, ge=0)
    brand_credibility: float = Field(15, ge=0)
    completeness: float = Field(15, ge=0)

    @field_validator("completeness")
    @classmethod
    def _not_all_zero(cls, v: float, info) -> float:
        if v + sum(info.data.values()) <= 0:
            raise ValueError("At least one weight must be above zero")
        return v


class CreatorProfile(BaseModel):
    """Set by the creator or manager. Empty fields mean 'not specified', never assumed."""
    display_name: Optional[str] = Field(default=None, max_length=80)
    platforms: list[str] = Field(default_factory=list)
    niches: list[str] = Field(default_factory=list)
    min_rate: Optional[float] = Field(default=None, ge=0)
    currency: str = "USD"
    excluded_keywords: list[str] = Field(default_factory=list)

    def is_set(self) -> bool:
        return bool(self.platforms or self.niches or self.min_rate or self.excluded_keywords)


class RiskConfig(BaseModel):
    """Fraud-risk thresholds (risk score 0-100) and false-positive protections."""
    review_at: int = Field(25, ge=1, le=99)      # at or above: recommend human review
    suspicious_at: int = Field(50, ge=2, le=99)  # at or above: treat as a likely scam pattern
    high_at: int = Field(75, ge=3, le=100)       # at or above: strong scam indicators
    trusted_domains: list[str] = Field(default_factory=list)
    dampen_weak_signals: bool = True

    @field_validator("high_at")
    @classmethod
    def _ascending(cls, v: int, info) -> int:
        review, suspicious = info.data.get("review_at"), info.data.get("suspicious_at")
        if review is not None and suspicious is not None and not (review < suspicious < v):
            raise ValueError("Thresholds must increase: review_at < suspicious_at < high_at")
        return v


class ReplyConfig(BaseModel):
    tone: str = Field("professional", pattern="^(professional|friendly|concise)$")


class ScoringConfig(BaseModel):
    weights: ScoringWeights = Field(default_factory=ScoringWeights)
    creator: CreatorProfile = Field(default_factory=CreatorProfile)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    reply: ReplyConfig = Field(default_factory=ReplyConfig)


def settings_path() -> Path:
    return Path(os.environ.get("DEALPILOT_SETTINGS", str(Path(__file__).resolve().parent / "settings.json")))


def load_config() -> ScoringConfig:
    path = settings_path()
    if path.exists():
        try:
            return ScoringConfig.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            pass  # a corrupt settings file falls back to defaults instead of crashing
    return ScoringConfig()


def save_config(config: ScoringConfig) -> None:
    settings_path().write_text(config.model_dump_json(indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------

class FactorScore(BaseModel):
    name: str
    status: str  # "scored" | "unknown"
    score: Optional[int] = None  # 0-100, None when unknown
    weight: float
    contribution: float = 0.0  # points this factor adds to value_score
    explanation: str


class Evaluation(BaseModel):
    score: int = Field(ge=0, le=100)          # final opportunity score (risk-adjusted)
    band: str
    value_score: int = Field(ge=0, le=100)    # deal value before risk
    risk_score: int = Field(ge=0, le=100)
    risk_multiplier: float
    coverage: float                            # share of total weight that could be scored
    priority: str                              # P1..P4
    priority_label: str
    next_step: str
    factors: list[FactorScore] = Field(default_factory=list)
    breakdown: dict[str, int] = Field(default_factory=dict)  # factor -> rounded contribution
    explanation: list[str] = Field(default_factory=list)
    caps_applied: list[str] = Field(default_factory=list)
    note: str = "Internal DealPilot score, not an official OVO Arena score."


# ---------------------------------------------------------------------------
# Factor scorers. Each returns (score 0-100 or None if unknown, explanation).
# They read only extracted deal facts, the email text and the creator profile.
# ---------------------------------------------------------------------------

def _compensation(deal, profile: CreatorProfile) -> tuple[Optional[int], str]:
    if deal.budget_candidates:
        return None, "Conflicting amounts (" + "; ".join(deal.budget_candidates) + "): not scored"
    amount = deal.budget_amount
    if amount is None:
        return None, "No compensation stated"
    same_currency = (deal.currency or profile.currency) == profile.currency
    if profile.min_rate and same_currency:
        ratio = amount / profile.min_rate if profile.min_rate else 0
        score = 10 if ratio < 0.5 else 40 if ratio < 1 else 75 if ratio < 1.5 else 100
        return score, (f"{deal.budget_text} is {ratio:.1f}x the creator's minimum rate "
                       f"({profile.min_rate:,.0f} {profile.currency})")
    score = (15 if amount < 500 else 35 if amount < 1000 else 60 if amount < 2500
             else 80 if amount < 5000 else 100)
    note = "" if same_currency or not profile.min_rate else \
        f" (currency {deal.currency} differs from the profile's {profile.currency})"
    return score, f"{deal.budget_text} on the default scale{note}"


def _creator_fit(deal, body: str, profile: CreatorProfile) -> tuple[Optional[int], str]:
    if not profile.is_set():
        return None, "No creator profile set: fit not scored"
    text = body.lower()
    blocked = [k for k in profile.excluded_keywords if k.strip() and k.lower() in text]
    if blocked:
        return 0, "Mentions excluded topic(s): " + ", ".join(blocked)
    parts, notes = [], []
    if profile.platforms:
        wanted = {p.lower() for p in profile.platforms}
        offered = {p.lower() for p in deal.platforms}
        if not offered:
            parts.append(50)
            notes.append("platform not stated")
        else:
            overlap = wanted & offered
            parts.append(100 if offered <= wanted else 60 if overlap else 0)
            notes.append(f"platforms {', '.join(deal.platforms)} vs creator's "
                         f"{', '.join(profile.platforms)}")
    if profile.niches:
        hits = [n for n in profile.niches if n.strip() and re.search(
            r"\b" + re.escape(n.lower()) + r"\b", text)]
        parts.append(100 if hits else 30)
        notes.append(f"niche match: {', '.join(hits)}" if hits else "no niche keywords found")
    if not parts:
        return None, "Profile has no platforms or niches to compare"
    return round(sum(parts) / len(parts)), "; ".join(notes)


UNIT_RE = re.compile(r"^(\d+|one|two|three|four|five)\b", re.I)
WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def _deliverable_units(deliverables: list[str]) -> int:
    total = 0
    for d in deliverables:
        m = UNIT_RE.match(d)
        total += (int(m.group(1)) if m.group(1).isdigit() else WORD_NUMS[m.group(1).lower()]) \
            if m else 1
    return total


def _requirements(deal, body: str) -> tuple[Optional[int], str]:
    if not deal.deliverables:
        return None, "Deliverables not stated: workload unknown"
    units = _deliverable_units(deal.deliverables)
    score, notes = 100, [f"{units} deliverable unit(s)"]
    if units > 8:
        score -= 35
        notes.append("very heavy workload")
    elif units > 5:
        score -= 20
        notes.append("heavy workload")
    text = body.lower()
    if re.search(r"\b(perpetual|in perpetuity|forever)\b", text) and not re.search(
            r"\b(no|not|without|non)[- ]?(?:\w+ ){0,2}(perpetual|in perpetuity)", text):
        score -= 25
        notes.append("perpetual usage rights")
    if re.search(r"\bexclusiv", text) and not re.search(
            r"\b(no|without|not|non)[- ]?(?:\w+ ){0,2}exclusiv", text):
        score -= 20
        notes.append("exclusivity requested")
    if re.search(r"\bwhitelist", text):
        score -= 10
        notes.append("whitelisting / paid ads usage")
    if len(deal.creator_requirements) >= 3:
        score -= 10
        notes.append("many creator requirements")
    return max(0, score), "; ".join(notes)


MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
DATE_RE = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\b|"
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|"
    r"\b(20\d\d)-(\d\d)-(\d\d)\b", re.I)
RELATIVE_RE = re.compile(r"\bwithin (\d+) (hours?|days?|weeks?)\b", re.I)


def _next_occurrence(month: int, day: int, today: date) -> Optional[date]:
    for year in (today.year, today.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if d >= today:
            return d
    return None


def _days_until_earliest(deal, body: str, today: date) -> Optional[int]:
    candidates: list[int] = []
    for text in deal.deadlines or []:
        for m in DATE_RE.finditer(text):
            if m.group(5):
                try:
                    d = date(int(m.group(5)), int(m.group(6)), int(m.group(7)))
                except ValueError:
                    continue
            else:
                month = MONTHS[(m.group(1) or m.group(4)).lower()[:3]]
                d = _next_occurrence(month, int(m.group(2) or m.group(3)), today)
                if d is None:
                    continue
            candidates.append((d - today).days)
    for m in RELATIVE_RE.finditer(body):
        n, unit = int(m.group(1)), m.group(2).lower()
        candidates.append(0 if unit.startswith("hour") else n * (7 if unit.startswith("week") else 1))
    return min(candidates) if candidates else None


def _deadline(deal, body: str, today: date, deadline_conflict: bool) -> tuple[Optional[int], str]:
    if deadline_conflict:
        return 30, "Dates conflict (see quality checks): needs clarification"
    days = _days_until_earliest(deal, body, today)
    if days is None:
        return None, "No deadline stated"
    score = 10 if days <= 1 else 40 if days <= 7 else 70 if days <= 14 else 100
    return score, f"Earliest deadline in {days} day(s); dates without a year use the next occurrence"


def _credibility(deal, sender: Optional[str]) -> tuple[Optional[int], str]:
    score, notes = 0, []
    if deal.brand_source == "email_text":
        score += 40
        notes.append(f"brand named in email ({deal.brand_name})")
    elif deal.brand_source == "sender_domain":
        score += 20
        notes.append("brand inferred from sender domain only")
    domain = (deal.contact_email or "").rsplit("@", 1)[-1].lower() if deal.contact_email else ""
    if domain and domain not in FREE_EMAIL_DOMAINS:
        token = re.sub(r"[^a-z0-9]", "", (deal.brand_name or "").lower().split(" ")[0]) \
            if deal.brand_name else ""
        if deal.brand_source == "sender_domain":
            score += 10
            notes.append("company domain (brand not named in the email)")
        elif token and token in domain.replace("-", ""):
            score += 30
            notes.append("sender domain matches brand")
        else:
            score += 10
            notes.append("company domain (does not match brand name)")
    elif domain:
        notes.append("free email provider")
    if deal.contact_name:
        score += 15
        notes.append("named contact")
    if deal.usage_rights or deal.timeline:
        score += 15
        notes.append("specific campaign terms")
    if not notes:
        return None, "No credibility signals available"
    return min(100, score), "; ".join(notes)


def _completeness(missing: list[str]) -> tuple[int, str]:
    score = max(0, 100 - 15 * len(missing))
    return score, ("All key details present" if not missing
                   else f"Missing {len(missing)}: {', '.join(missing)}")


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

PRIORITIES = {
    "P1": "Pursue now",
    "P2": "Worth pursuing",
    "P3": "Low priority",
    "P4": "Do not pursue",
}


def _band(score: int) -> str:
    return "excellent" if score >= 90 else "high" if score >= 70 else \
        "medium" if score >= 40 else "low"


def evaluate(deal, body: str, sender: Optional[str], risk_score: int, label: str,
             missing: list[str], deadline_conflict: bool = False,
             config: Optional[ScoringConfig] = None, today: Optional[date] = None) -> Evaluation:
    """label is the classification value (e.g. 'scam', 'spam', 'high_value_opportunity')."""
    config = config or load_config()
    today = today or date.today()
    w = config.weights.model_dump()
    raw = {
        "compensation": _compensation(deal, config.creator),
        "creator_fit": _creator_fit(deal, body, config.creator),
        "campaign_requirements": _requirements(deal, body),
        "deadline_feasibility": _deadline(deal, body, today, deadline_conflict),
        "brand_credibility": _credibility(deal, sender),
        "completeness": _completeness(missing),
    }
    known_weight = sum(w[f] for f in FACTORS if raw[f][0] is not None)
    total_weight = sum(w.values())
    factors: list[FactorScore] = []
    value = 0.0
    for f in FACTORS:
        score, why = raw[f]
        if score is None or known_weight == 0:
            factors.append(FactorScore(name=f, status="unknown", weight=w[f], explanation=why))
            continue
        contribution = score * w[f] / known_weight
        value += contribution
        factors.append(FactorScore(name=f, status="scored", score=score, weight=w[f],
                                   contribution=round(contribution, 1), explanation=why))

    caps: list[str] = []
    value_score = round(value)
    multiplier = round(1 - risk_score / 100, 2)
    final = round(value_score * multiplier)
    if label == "spam":
        final = 0
        caps.append("Spam: score set to 0")
    if deal.budget_amount is None and label not in ("spam", "scam") and final > NO_BUDGET_CAP:
        final = NO_BUDGET_CAP
        caps.append(f"No confirmed compensation: capped at {NO_BUDGET_CAP}")

    if label in ("spam", "scam") or risk_score >= 50:
        priority = "P4"
    elif label == "low_value":
        priority = "P3" if final >= 25 else "P4"  # unpaid/gifted or below-floor offers
    elif final >= 75 and risk_score < 25:
        priority = "P1"
    elif final >= 50:
        priority = "P2"
    elif final >= 25:
        priority = "P3"
    else:
        priority = "P4"

    asks = [m for m in missing][:3]
    if priority == "P1":
        next_step = "Reply today and request the contract and brief."
    elif priority == "P2":
        next_step = ("Reply within 24 hours and ask for: " + ", ".join(asks) + ".") if asks \
            else "Reply within 24 hours; review terms before committing."
    elif priority == "P3":
        next_step = ("Low value as offered. Ask for " + ", ".join(asks) + " or decline.") if asks \
            else "Decline politely or counter with your standard rate."
    elif label == "spam":
        next_step = "Ignore. No reply needed."
    elif label == "scam" or risk_score >= 50:
        next_step = "Do not pay or share details. Verify the sender independently."
    else:
        next_step = "Not worth pursuing as offered."

    explanation = [f"Deal value {value_score}/100 from {sum(1 for x in factors if x.status == 'scored')}"
                   f" of {len(FACTORS)} factors ({known_weight / total_weight:.0%} of weight scored)",
                   f"Scam-risk adjustment x{multiplier} (risk {risk_score}/100)",
                   f"Opportunity score {final}/100: {priority} {PRIORITIES[priority]}"]
    explanation += caps

    return Evaluation(
        score=final, band=_band(final), value_score=value_score, risk_score=risk_score,
        risk_multiplier=multiplier, coverage=round(known_weight / total_weight, 2),
        priority=priority, priority_label=PRIORITIES[priority], next_step=next_step,
        factors=factors, breakdown={x.name: round(x.contribution) for x in factors},
        explanation=explanation, caps_applied=caps,
    )


def config_to_json(config: ScoringConfig) -> str:
    return json.dumps(config.model_dump(), indent=2)
