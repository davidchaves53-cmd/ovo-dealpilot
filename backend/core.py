"""OVO DealPilot core pipeline: rules-first analysis of brand sponsorship emails.

Pipeline: validate input -> extract deal details -> score scam risk -> classify -> draft reply.

Everything here runs with no API key and no network. An optional LLM layer can be added on
top later; these rules stay as the fallback when the API is unavailable.

Safety:
- Email text is untrusted data. Nothing in it is ever executed or obeyed; text that looks like
  instructions to an AI is flagged as a risk signal.
- Replies are drafts only. Nothing is sent.
- Extraction only reports what appears in the email; missing facts stay None.

PROVISIONAL: labels and the arena mapping (`to_arena_record`) must be checked against the
official starter kit once it is released.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path
from typing import Callable, Iterable, Optional

import llm
import replies
import risk as risk_engine
import scoring
from schemas import (
    Analysis,
    Category,
    Classification,
    DealDetails,
    EmailInput,
    Evidence,
    QualityCheck,
    ReplyDraft,
    ResponseType,
    RiskFlag,
    RiskResult,
    StageTiming,
    Triage,
)

MAX_BODY_CHARS = 20_000
HIGH_VALUE_MIN_BUDGET = 2_000.0
LOW_BUDGET_MAX = 500.0
SCAM_RISK_THRESHOLD = 50

FREE_EMAIL_DOMAINS = {
    "freemail.example.com", "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com",
    "icloud.com", "proton.me", "protonmail.com", "mail.com", "gmx.com", "yandex.com",
}


class EmailInputError(ValueError):
    """Raised when the input email is empty or unusable."""


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PREFIX = r"(?:USD|US\$|CA\$|C\$|AU\$|A\$|NZ\$|S\$|CAD|AUD|EUR|GBP|\$|€|£)"
_NUMBER = r"(\d[\d,.]*\d|\d)"
MONEY_PREFIX_RE = re.compile(_PREFIX + r" ?" + _NUMBER + r" ?([kK])?(?![\w])")
MONEY_SUFFIX_RE = re.compile(r"\b" + _NUMBER + r" ?([kK])? ?(USD|dollars|EUR|euros?|€|GBP|£|CAD|AUD)(?!\w)",
                             re.I)
RANGE_RE = re.compile(_PREFIX + r" ?" + _NUMBER + r" ?([kK])? ?(?:-|–|—|to) ?" + _PREFIX + r"? ?"
                      + _NUMBER + r" ?([kK])?(?![\w])")
PER_UNIT_RE = re.compile(r"\s*(?:per|/|a|each)\s*(?:post|video|reel|story|tiktok|deliverable|short)s?\b",
                         re.I)
DELIVERABLE_RE = re.compile(
    r"\b((?:\d+|one|two|three|four|five)\s+(?:x\s+)?)?"
    r"(instagram reels?|instagram posts?|instagram stor(?:y|ies)|tiktok videos?|tiktoks?|"
    r"youtube integrations?|youtube videos?|youtube shorts?|dedicated videos?|reels?|"
    r"stor(?:y|ies)|livestreams?|(?:sponsored |twitch )?streams?|blog posts?|podcast ads?|"
    r"ad reads?|carousels?|ugc videos?)\b",
    re.I,
)
TIMELINE_RE = re.compile(
    r"\b(?:by|before|deadline:?|due|go[- ]live(?: date)?:?|launch(?:es|ing)? on|within|starting)\s+"
    r"([^.\n]{3,40})",
    re.I,
)
USAGE_RE = re.compile(
    r"[^.\n]*\b(usage rights|whitelisting|paid usage|perpetual|exclusivity|licen[cs]e)\b[^.\n]*",
    re.I,
)
CAMPAIGN_TYPES = [
    "product launch", "brand ambassador", "ambassador", "affiliate", "gifted",
    "sponsored post", "sponsored video", "ugc", "giveaway", "event appearance", "brand deal",
]
BRAND_LINE_RE = re.compile(r"^\s*(?:brand|company)\s*:\s*(.+)$", re.I | re.M)
BRAND_PHRASE_RE = re.compile(
    r"\b(?:on behalf of|from the team at|representative of|representing|team at|"
    r"work(?:ing)? (?:at|for)|from|at|with)\s+"
    r"([A-Z][\w&'-]*(?:\s+[A-Z][\w&'-]*){0,3})"
)
SIGNOFF_RE = re.compile(
    r"(?:best|regards|thanks|thank you|cheers|sincerely|warmly)[,!.]?[ \t]*\n+[ \t]*"
    r"([A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+)?)",
    re.I,
)
NOT_BRANDS = {
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December", "The", "Our", "Your", "We", "I",
}


def _parse_amount(number: str, k_suffix: Optional[str]) -> Optional[float]:
    """Handles 2,500 / 2.500 (European thousands) / 1,250.50 / 1.250,50 / 2.5k."""
    s = number.strip()
    if "," in s and "." in s:
        decimal = "," if s.rfind(",") > s.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        s = s.replace(thousands, "").replace(decimal, ".")
    elif "," in s:
        s = s.replace(",", "") if len(s.rsplit(",", 1)[1]) == 3 else s.replace(",", ".")
    elif "." in s:
        if s.count(".") > 1 or (len(s.rsplit(".", 1)[1]) == 3 and not k_suffix):
            s = s.replace(".", "")
    try:
        value = float(s)
    except ValueError:
        return None
    return value * 1000 if k_suffix else value


_WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
              "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
              "twenty-five": 25, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
              "eighty": 80, "ninety": 90, "a": 1}
WORD_MONEY_RE = re.compile(
    r"\b((?:" + "|".join(sorted(_WORD_NUMS, key=len, reverse=True)) + r")"
    r"(?:[ -](?:" + "|".join(sorted(_WORD_NUMS, key=len, reverse=True)) + r"))?)\s+"
    r"(hundred|thousand)(?:\s+(?:and\s+)?(?:(\w+)\s+hundred))?\s+(dollars|euros|pounds|usd|eur|gbp)\b",
    re.I)
TOKEN_MONEY_RE = re.compile(r"\b(\d[\d,.]*\d|\d) ?([kK])? ?(USDT|USDC|BTC|ETH)\b")
OVERPAYMENT_RE = re.compile(r"\b(overpa(?:y|id|yment)|keep \$?[\d,.]+ ?k? (?:as|for) your fee|"
                            r"(?:send|wire|transfer|return) (?:back )?the (?:difference|extra|balance|rest|remainder))\b",
                            re.I)
_WORD_CURRENCY = {"dollars": "USD", "usd": "USD", "euros": "EUR", "eur": "EUR", "pounds": "GBP", "gbp": "GBP"}


def _words_to_number(words: str) -> Optional[int]:
    total = 0
    for part in re.split(r"[ -]", words.lower()):
        if part not in _WORD_NUMS:
            return None
        total += _WORD_NUMS[part]
    return total


def extract_word_amount(text: str) -> Optional[tuple[str, float, str]]:
    """'two thousand dollars' -> ('two thousand dollars', 2000.0, 'USD'). Simple forms only."""
    m = WORD_MONEY_RE.search(text)
    if not m:
        return None
    base = _words_to_number(m.group(1))
    if base is None:
        return None
    value = base * (1000 if m.group(2).lower() == "thousand" else 100)
    if m.group(3):
        extra = _words_to_number(m.group(3))
        if extra is None:
            return None
        value += extra * 100
    return m.group(0).strip(), float(value), _WORD_CURRENCY[m.group(4).lower()]


def extract_token_amount(text: str) -> Optional[tuple[str, float]]:
    """'4,000 USDT' -> ('4,000 USDT', 4000.0). Crypto tokens have no ISO currency code."""
    m = TOKEN_MONEY_RE.search(text)
    if not m:
        return None
    amount = _parse_amount(m.group(1), m.group(2))
    return (m.group(0).strip(), amount) if amount is not None else None


def extract_budget(text: str) -> tuple[Optional[str], Optional[float]]:
    """Return the largest money amount mentioned, as (original text, number)."""
    best: tuple[Optional[str], Optional[float]] = (None, None)
    for regex in (MONEY_PREFIX_RE, MONEY_SUFFIX_RE):
        for m in regex.finditer(text):
            amount = _parse_amount(m.group(1), m.group(2))
            if amount is not None and (best[1] is None or amount > best[1]):
                unit = PER_UNIT_RE.match(text, m.end())
                best = ((m.group(0) + (unit.group(0) if unit else "")).strip(), amount)
    return best


def extract_deliverables(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in DELIVERABLE_RE.finditer(text):
        phrase = " ".join(m.group(0).split())
        key = phrase.lower()
        if key not in seen:
            seen.add(key)
            found.append(phrase)
    return found


def _domain(address: Optional[str]) -> Optional[str]:
    if not address or "@" not in address:
        return None
    return address.rsplit("@", 1)[1].strip().lower().rstrip(">")


BRAND_SUBJECT_RE = re.compile(
    r"(?:^|[,.!?]\s+|\n)([A-Z][\w&'-]*(?:\s+[A-Z][\w&'-]*){0,3})\s+(?:here\b|is offering|"
    r"would like|would love|wants|will pay|is launching|is putting|is planning)")
BRAND_WE_ARE_RE = re.compile(r"\b(?:we're|we are)\s+([A-Z][\w&'-]*(?:\s+[A-Z][\w&'-]*){0,3})")


def extract_brand(text: str, sender: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Return (brand name, source). Source is 'email_text' or 'sender_domain'."""
    line = BRAND_LINE_RE.search(text)
    if line:
        return line.group(1).strip()[:80], "email_text"
    for regex in (BRAND_PHRASE_RE, BRAND_SUBJECT_RE, BRAND_WE_ARE_RE):
        for m in regex.finditer(text):
            name = m.group(1).strip()
            if name.split()[0] not in NOT_BRANDS and name not in NOT_BRANDS:
                return name[:80], "email_text"
    domain = _domain(sender)
    if domain and domain not in FREE_EMAIL_DOMAINS:
        label = domain.split(".")[0]
        return label.replace("-", " ").title(), "sender_domain"
    return None, None


CURRENCY_SYMBOLS = {"$": "USD", "US$": "USD", "USD": "USD", "DOLLARS": "USD",
                    "€": "EUR", "EUR": "EUR", "EURO": "EUR", "EUROS": "EUR", "£": "GBP", "GBP": "GBP",
                    "CA$": "CAD", "C$": "CAD", "CAD": "CAD", "AU$": "AUD", "A$": "AUD", "AUD": "AUD",
                    "NZ$": "NZD", "S$": "SGD"}
COMPENSATION_SENTENCE_RE = re.compile(
    r"\b(budget|compensation|rate|fee|offer(?:ing)?|pay(?:ing)? you|total|stretch to|"
    r"we(?:'d| would| will| can)? pay)\b", re.I)


def extract_money_mentions(text: str) -> list[tuple[str, float, Optional[str]]]:
    """All money amounts as (original text, amount, ISO currency)."""
    mentions = []
    for m in MONEY_PREFIX_RE.finditer(text):
        amount = _parse_amount(m.group(1), m.group(2))
        symbol = m.group(0).split(m.group(1))[0].strip().upper()
        if amount is not None:
            mentions.append((m.group(0).strip(), amount, CURRENCY_SYMBOLS.get(symbol)))
    for m in MONEY_SUFFIX_RE.finditer(text):
        amount = _parse_amount(m.group(1), m.group(2))
        if amount is not None:
            mentions.append((m.group(0).strip(), amount, CURRENCY_SYMBOLS.get(m.group(3).upper())))
    return mentions


def extract_range(text: str) -> Optional[tuple[str, float, float]]:
    """A stated budget range like '$3,000-$5,000' -> (text, low, high)."""
    m = RANGE_RE.search(text)
    if not m:
        return None
    lo, hi = _parse_amount(m.group(1), m.group(2)), _parse_amount(m.group(3), m.group(4))
    if lo is None or hi is None or hi <= lo:
        return None
    return m.group(0).strip(), lo, hi


FEE_AFTER_RE = re.compile(r"^\s*(?:[a-z-]+\s){0,2}(?:fee|deposit|charge)\b", re.I)


def compensation_candidates(text: str) -> list[tuple[str, float, Optional[str]]]:
    """Distinct amounts that appear in sentences about pay/budget. Amounts that are fees the
    creator would pay ("$99 processing fee") are not compensation."""
    found: dict[float, tuple[str, float, Optional[str]]] = {}
    for sentence in re.split(r"(?<=[.!?\n])", text):
        if COMPENSATION_SENTENCE_RE.search(sentence):
            for mention in extract_money_mentions(sentence):
                pos = sentence.find(mention[0])
                if pos >= 0 and FEE_AFTER_RE.match(sentence[pos + len(mention[0]):]):
                    continue
                found.setdefault(mention[1], mention)
    return list(found.values())


PLATFORMS = [("instagram", "Instagram"), ("tiktok", "TikTok"), ("youtube", "YouTube"),
             ("twitch", "Twitch"), ("snapchat", "Snapchat"), ("pinterest", "Pinterest"),
             ("linkedin", "LinkedIn"), ("facebook", "Facebook"), ("twitter", "X/Twitter"),
             ("podcast", "Podcast"), ("blog", "Blog")]
DESCRIPTION_RE = re.compile(
    r"\b(campaign|launch|promot\w*|featur\w*|showcase|collaborat\w*|partner\w*|sponsor\w*)\b",
    re.I)
REQUIREMENT_RE = re.compile(
    r"\b(must|required|requirements?|minimum|at least|based in|located in|"
    r"exclusivity|exclusive|no competing|approval)\b", re.I)
GREETING_RE = re.compile(r"^\s*(hi|hello|hey|dear|greetings)\b[^,!]*[,!]?\s*", re.I)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [" ".join(p.split()) for p in parts if p.strip()]


def extract_platforms(text: str) -> list[str]:
    lowered = text.lower()
    found = [(lowered.find(key), name) for key, name in PLATFORMS if key in lowered]
    return [name for _, name in sorted(found)]


def extract_description(text: str) -> Optional[str]:
    for sentence in _sentences(text):
        cleaned = GREETING_RE.sub("", sentence) if GREETING_RE.match(sentence) else sentence
        if DESCRIPTION_RE.search(cleaned) and len(cleaned) >= 15:
            return cleaned[:200]
    return None


def extract_requirements(text: str) -> list[str]:
    return [s[:200] for s in _sentences(text) if REQUIREMENT_RE.search(s)
            and not USAGE_RE.fullmatch(s)][:5]


VAGUE_DATE_RE = re.compile(
    r"\b(?:(?:first|second|third|last|final) week of|(?:early|mid|late|end of|beginning of)[ -]?)\s*"
    r"(?:january|february|march|april|may|june|july|august|september|october|november|december)\b|"
    r"\b(?:today|tonight|tomorrow|this week|next week|this weekend|end of (?:the )?(?:week|month))\b",
    re.I)


def extract_deadlines(text: str) -> list[str]:
    out = []
    for s in _sentences(text):
        if _dates_in(s) or re.search(r"\bwithin \d+ (?:days|weeks|hours)\b", s, re.I) \
                or VAGUE_DATE_RE.search(s):
            out.append(s[:160])
    return out[:5]


def extract_deal(email: EmailInput) -> DealDetails:
    text = email.body
    budget_text, budget_amount = extract_budget(text)
    mentions = extract_money_mentions(text)
    currencies = {c for _, _, c in mentions if c}
    currency = currencies.pop() if len(currencies) == 1 else None
    if budget_amount is None:
        word = extract_word_amount(text)
        token = extract_token_amount(text)
        if word:
            budget_text, budget_amount, currency = word
        elif token:
            budget_text, budget_amount = token  # currency stays None: not an ISO currency
    candidates = compensation_candidates(text)
    stated_range = extract_range(text)
    if stated_range:
        # A range is not a conflict: keep the stated text and use the lower bound.
        rng_text, low, high = stated_range
        candidates = [c for c in candidates if c[1] not in (low, high)]
        budget_text, budget_amount = rng_text, low
    if OVERPAYMENT_RE.search(text) and len({m[1] for m in mentions}) > 1:
        # Overpay-and-refund pattern: the cheque amount is not the creator's pay. Don't pick one.
        candidates = list({m[1]: m for m in mentions}.values())
    candidate_texts = [c[0] for c in candidates]
    if len(candidates) > 1:
        # Conflicting compensation figures: report them, don't pick one.
        budget_text = "Conflicting amounts: " + "; ".join(candidate_texts)
        budget_amount = None
    timeline = TIMELINE_RE.search(text)
    usage = USAGE_RE.search(text)
    lowered = text.lower()
    campaign = next((c for c in CAMPAIGN_TYPES if c in lowered), None)
    signoff = SIGNOFF_RE.search(text)
    sender_email = None
    if email.sender:
        match = EMAIL_RE.search(email.sender)
        sender_email = match.group(0) if match else None
    body_email = EMAIL_RE.search(text)
    brand_name, brand_source = extract_brand(text, sender_email)
    return DealDetails(
        brand_name=brand_name,
        brand_source=brand_source,
        campaign_type=campaign,
        campaign_description=extract_description(text),
        platforms=extract_platforms(f"{email.subject or ''} {text}"),
        deadlines=extract_deadlines(text),
        creator_requirements=extract_requirements(text),
        budget_text=budget_text,
        budget_amount=budget_amount,
        currency=currency,
        budget_candidates=candidate_texts if len(candidates) > 1 else [],
        deliverables=extract_deliverables(text),
        timeline=timeline.group(1).strip() if timeline else None,
        usage_rights=usage.group(0).strip()[:160] if usage else None,
        contact_name=signoff.group(1).strip() if signoff else None,
        contact_email=sender_email or (body_email.group(0) if body_email else None),
    )


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

SPAM_RE = re.compile(
    r"\b(unsubscribe|seo services|grow your followers|buy followers|backlinks|guest post|"
    r"(?:web design|video editing|editing|marketing|promotion) services|you(?:'ve| have) won|"
    r"giveaway winner|click here|book here|plans from|enroll now)\b", re.I)
DEAL_RE = re.compile(
    r"\b(campaign|collaboration|collab|partnership|work(?:ing)? together|sponsor(?:ship|ed)?|paid|rate card|brief|"
    r"budget|compensation|deliverables?)\b", re.I)
LOW_VALUE_RE = re.compile(
    r"\b(gifted|gift you|free product|free (?:tasting )?(?:kit|sample|box)|no strings attached|"
    r"no obligation|product only|in exchange for (?:a )?(?:free )?product|"
    r"commission only|affiliate only|exposure|no budget|unpaid)\b", re.I)


def _confidence(supporting: int, conflicting: int) -> float:
    """Confidence = 0.5 + 0.1 per supporting signal - 0.1 per conflicting signal,
    kept between 0.35 and 0.95. Rules can't be certain, so it never reaches 1.0."""
    return round(max(0.35, min(0.95, 0.5 + 0.1 * supporting - 0.1 * conflicting)), 2)


def classify(email: EmailInput, deal: DealDetails, risk: RiskResult) -> Classification:
    text = f"{email.subject or ''}\n{email.body}"
    spam_hits = len(SPAM_RE.findall(text))
    deal_hits = len(DEAL_RE.findall(text))
    low_hits = len(LOW_VALUE_RE.findall(text))
    has_budget = deal.budget_amount is not None
    has_deliverables = bool(deal.deliverables)

    threshold = risk.thresholds.get("suspicious_at", SCAM_RISK_THRESHOLD)
    if risk.score >= threshold:
        reasons = [f"Risk score {risk.score} (≥ {threshold})",
                   "These are warning signs, not proof of fraud: verify before engaging"]
        reasons += [f"{f.rule} (+{f.points})" for f in risk.flags]
        return Classification(label=Category.SCAM,
                              confidence=_confidence(len(risk.flags), int(has_deliverables)),
                              reasons=reasons)

    if spam_hits and deal_hits < 2:
        return Classification(label=Category.SPAM,
                              confidence=_confidence(spam_hits + 1, deal_hits),
                              reasons=[f"{spam_hits} spam/marketing signal(s)",
                                       f"only {deal_hits} sponsorship signal(s)"])

    if low_hits and (not has_budget or (deal.budget_amount or 0) < LOW_BUDGET_MAX):
        return Classification(label=Category.LOW_VALUE,
                              confidence=_confidence(low_hits + int(not has_budget), int(has_budget)),
                              reasons=["Unpaid, gifted or commission-only terms",
                                       "No meaningful cash budget"])

    if has_budget and (deal.budget_amount or 0) < LOW_BUDGET_MAX and (deal_hits or has_deliverables):
        return Classification(label=Category.LOW_VALUE, confidence=_confidence(2, 0),
                              reasons=[f"Budget {deal.budget_text} is below {LOW_BUDGET_MAX:.0f}"])

    injected = any(f.rule == "ai_instruction_injection" for f in risk.flags)
    if (has_budget and has_deliverables and (deal.budget_amount or 0) >= HIGH_VALUE_MIN_BUDGET
            and risk.score < 25 and not injected):
        supporting = 2 + int(bool(deal.brand_name)) + int(bool(deal.timeline))
        return Classification(label=Category.HIGH_VALUE,
                              confidence=_confidence(supporting, int(risk.score > 0)),
                              reasons=[f"Budget {deal.budget_text}",
                                       f"Clear deliverables: {', '.join(deal.deliverables)}",
                                       f"Low risk ({risk.score})"])

    if deal_hits or has_budget or has_deliverables:
        missing = [name for name, ok in (("budget", has_budget),
                                         ("deliverables", has_deliverables),
                                         ("brand", bool(deal.brand_name))) if not ok]
        reasons = [f"{deal_hits} sponsorship signal(s)"]
        if injected:
            reasons.append("Contains AI-manipulation text: capped at potential deal")
        if missing:
            reasons.append("Missing: " + ", ".join(missing))
        supporting = deal_hits + int(has_budget) + int(has_deliverables) + int(bool(deal.brand_name))
        return Classification(label=Category.POTENTIAL_DEAL,
                              confidence=_confidence(supporting, len(missing)),
                              reasons=reasons)

    if "?" in email.body:
        return Classification(label=Category.POTENTIAL_DEAL, confidence=0.35,
                              reasons=["Vague inquiry: no deal details yet", "Missing: budget, deliverables"])
    return Classification(label=Category.LOW_VALUE, confidence=0.35,
                          reasons=["No sponsorship signals found"])


# ---------------------------------------------------------------------------
# Validation warnings, recommended action, reply drafts
# ---------------------------------------------------------------------------

def validation_warnings(deal: DealDetails, label: Category) -> list[str]:
    if label in (Category.SPAM, Category.SCAM):
        return []
    warnings = []
    if deal.budget_amount is None:
        warnings.append("No budget stated")
    if not deal.deliverables:
        warnings.append("No deliverables stated")
    if not deal.timeline:
        warnings.append("No timeline stated")
    if not deal.contact_email:
        warnings.append("No contact email found")
    if not deal.usage_rights:
        warnings.append("Usage rights not mentioned")
    return warnings


RECOMMENDED_ACTIONS = {
    Category.HIGH_VALUE: "Pursue: reply today and ask for the contract",
    Category.POTENTIAL_DEAL: "Request missing details before committing",
    Category.LOW_VALUE: "Decline politely or deprioritise",
    Category.SPAM: "Ignore: no reply needed",
    Category.SCAM: "Do not engage or pay anything: verify the sender independently",
}


def draft_reply(email: EmailInput, deal: DealDetails, label: Category,
                config: Optional[scoring.ScoringConfig] = None,
                extra_asks: Optional[list[str]] = None) -> ReplyDraft:
    """Initial template draft (no LLM call). See replies.py for the rules drafts follow."""
    config = config or scoring.ScoringConfig()
    d = replies.generate(email.subject, email.body, deal, label, tone=config.reply.tone,
                         extra_asks=extra_asks,
                         creator_name=config.creator.display_name,
                         min_rate=config.creator.min_rate, rate_currency=config.creator.currency)
    return ReplyDraft(response_type=d.response_type, subject=d.subject, body=d.body)


# ---------------------------------------------------------------------------
# Intent, evidence, opportunity score
# ---------------------------------------------------------------------------

def detect_intent(email: EmailInput, deal: DealDetails, risk: RiskResult) -> tuple[str, bool]:
    """Return (intent, is_brand_deal). Deterministic, no LLM."""
    text = f"{email.subject or ''}\n{email.body}"
    rules = {f.rule for f in risk.flags}
    if rules & {"credential_request", "upfront_fee", "crypto_payment", "untraceable_payment"}:
        return "payment_or_credential_request", False
    if SPAM_RE.search(text) and len(DEAL_RE.findall(text)) < 2:
        return "marketing_or_spam", False
    if DEAL_RE.search(text) or deal.budget_amount is not None or deal.deliverables \
            or deal.budget_candidates:
        return "brand_collaboration_offer", True
    if "?" in email.body:
        return "general_inquiry", False
    return "other", False


def _first_match(regex: re.Pattern[str], text: str) -> Optional[str]:
    m = regex.search(text)
    return _sentence_around(text, m.start(), m.end()) if m else None


def _sentence_around(text: str, start: int, end: int, limit: int = 140) -> str:
    left = max(text.rfind("\n", 0, start), text.rfind(". ", 0, start))
    right_candidates = [i for i in (text.find("\n", end), text.find(". ", end)) if i != -1]
    right = min(right_candidates) if right_candidates else len(text)
    return " ".join(text[left + 1:right + 1].split())[:limit]


def collect_evidence(email: EmailInput, deal: DealDetails, risk: RiskResult,
                     label: Category) -> list[Evidence]:
    """Quotes from the email that support the decision. Every quote is copied from the input."""
    text = email.body
    ev: list[Evidence] = []
    if label == Category.SCAM:
        for f in risk.flags:
            if f.evidence and f.evidence.lower() in text.lower():
                m = re.search(re.escape(f.evidence), text, re.I)
                ev.append(Evidence(signal=f.rule, quote=_sentence_around(text, m.start(), m.end())))
        return ev
    if label == Category.SPAM:
        quote = _first_match(SPAM_RE, text)
        return [Evidence(signal="spam_language", quote=quote)] if quote else []
    for name, regex in (("compensation", MONEY_PREFIX_RE), ("deliverables", DELIVERABLE_RE),
                        ("deal_language", DEAL_RE), ("unpaid_terms", LOW_VALUE_RE),
                        ("timeline", TIMELINE_RE), ("usage_rights", USAGE_RE)):
        quote = _first_match(regex, text)
        if quote:
            ev.append(Evidence(signal=name, quote=quote))
    return ev


# ---------------------------------------------------------------------------
# Quality control
# ---------------------------------------------------------------------------

_MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august",
                "september", "october", "november", "december"]
MONTHS = {m: i for i, m in enumerate(_MONTH_NAMES, start=1)}
MONTHS.update({m[:3]: i for i, m in enumerate(_MONTH_NAMES, start=1)})
MONTHS["sept"] = 9
MONTH_DAY_RE = re.compile(
    r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b|"
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(sorted(MONTHS, key=len, reverse=True))
    + r")\b", re.I)
ISO_DATE_RE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
DRAFT_DEADLINE_RE = re.compile(r"\b(draft|deadline|due|submit|content by)\b", re.I)
GO_LIVE_RE = re.compile(r"\b(go[- ]live|publish|post(?:ing)? date|launch|live on)\b", re.I)
OVERCLAIM_RE = re.compile(
    r"\b(we accept|we(?:'d| would)? agree to|we(?:'ve| have) (?:confirmed|signed|agreed)|"
    r"(?:it'?s|this is|consider it) (?:confirmed|a deal)|we guarantee|guaranteed|deal is done|"
    r"count us in|we(?:'| a)re in)\b", re.I)


def _dates_in(sentence: str) -> list[tuple[int, int]]:
    out = []
    for m in MONTH_DAY_RE.finditer(sentence):
        month = m.group(1) or m.group(4)
        day = m.group(2) or m.group(3)
        out.append((MONTHS[month.lower()], int(day)))
    for m in ISO_DATE_RE.finditer(sentence):
        out.append((int(m.group(2)), int(m.group(3))))
    return out


def _valid_month_day(month: int, day: int) -> bool:
    try:
        date(2028, month, day)  # leap year, so Feb 29 is allowed
        return True
    except ValueError:
        return False


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def check_extraction_grounded(email: EmailInput, deal: DealDetails) -> QualityCheck:
    source = _norm(email.body)
    sender = _norm(email.sender or "")
    unsupported = []
    fields = {"budget_text": None if deal.budget_candidates else deal.budget_text,
              "timeline": deal.timeline, "usage_rights": deal.usage_rights,
              "contact_name": deal.contact_name}
    if deal.brand_source == "email_text":
        fields["brand_name"] = deal.brand_name
    for name, value in fields.items():
        if value and _norm(value) not in source:
            unsupported.append(name)
    if deal.campaign_description and _norm(deal.campaign_description) not in source:
        unsupported.append("campaign_description")
    for d in deal.deliverables:
        if _norm(d) not in source:
            unsupported.append(f"deliverable '{d}'")
    for group, values in (("deadline", deal.deadlines), ("requirement", deal.creator_requirements)):
        for v in values:
            if _norm(v) not in source:
                unsupported.append(f"{group} '{v[:30]}'")
    if deal.contact_email and _norm(deal.contact_email) not in source + " " + sender:
        unsupported.append("contact_email")
    if unsupported:
        return QualityCheck(check="extraction_grounded", passed=False,
                            detail="Not found in the email: " + ", ".join(unsupported))
    return QualityCheck(check="extraction_grounded", passed=True,
                        detail="Every extracted value appears in the original email")


def check_money(email: EmailInput, deal: DealDetails) -> QualityCheck:
    mentions = extract_money_mentions(email.body)
    currencies = {c for _, _, c in mentions if c}
    if len(currencies) > 1:
        return QualityCheck(check="financial_consistency", passed=False,
                            detail="Mixed currencies: " + ", ".join(sorted(currencies)))
    if deal.budget_candidates:
        return QualityCheck(check="financial_consistency", passed=False,
                            detail="Conflicting compensation: " + "; ".join(deal.budget_candidates))
    if deal.budget_amount is not None and deal.budget_amount <= 0:
        return QualityCheck(check="financial_consistency", passed=False,
                            detail="Budget is zero or negative")
    detail = (f"Single amount {deal.budget_text} ({deal.currency or 'currency unknown'})"
              if deal.budget_text else "No amounts to check")
    return QualityCheck(check="financial_consistency", passed=True, detail=detail)


def check_deadlines(email: EmailInput) -> QualityCheck:
    drafts, go_lives, invalid = [], [], []
    for sentence in re.split(r"(?<=[.!?\n])", email.body):
        for md in _dates_in(sentence):
            if not _valid_month_day(*md):
                invalid.append(md)
                continue
            if DRAFT_DEADLINE_RE.search(sentence):
                drafts.append(md)
            elif GO_LIVE_RE.search(sentence):
                go_lives.append(md)
    if invalid:
        return QualityCheck(check="deadline_consistency", passed=False,
                            detail=f"Impossible date(s): {invalid}")
    if len(set(go_lives)) > 1:
        return QualityCheck(check="deadline_consistency", passed=False,
                            detail="Multiple different go-live dates")
    if drafts and go_lives and max(drafts) > min(go_lives):
        return QualityCheck(check="deadline_consistency", passed=False,
                            detail="Draft deadline falls after the go-live date")
    return QualityCheck(check="deadline_consistency", passed=True,
                        detail="No date conflicts found" if (drafts or go_lives)
                        else "No dates to check")


def check_reply_claims(reply_body: str, email_body: str) -> QualityCheck:
    """Reply must not state amounts or dates absent from the email, or commit to the deal.
    This also guards any future LLM-written reply."""
    source = _norm(email_body)
    problems = []
    for text, _, _ in extract_money_mentions(reply_body):
        if _norm(text) not in source:
            problems.append(f"amount {text} not in email")
    email_dates = set(_dates_in(email_body))
    for md in _dates_in(reply_body):
        if md not in email_dates:
            problems.append(f"date {md} not in email")
    m = OVERCLAIM_RE.search(reply_body)
    if m:
        problems.append(f"commits on the creator's behalf ('{m.group(0)}')")
    if problems:
        return QualityCheck(check="reply_claims_supported", passed=False,
                            detail="; ".join(problems))
    return QualityCheck(check="reply_claims_supported", passed=True,
                        detail="Reply states no amounts, dates or commitments beyond the email")


def check_reply_appropriate(label: Category, reply: ReplyDraft) -> QualityCheck:
    ok = reply.response_type in replies.ALLOWED[label]
    return QualityCheck(
        check="reply_appropriate", passed=ok,
        detail=f"'{reply.response_type.value}' {'fits' if ok else 'does not fit'} '{label.value}'")


def check_single_label(c: Classification) -> QualityCheck:
    ok = isinstance(c.label, Category)
    return QualityCheck(check="single_classification", passed=ok,
                        detail="Exactly one label assigned" if ok else "Invalid label")


# ---------------------------------------------------------------------------
# Uncertainty: missing info and human review
# ---------------------------------------------------------------------------

def missing_fields(deal: DealDetails, label: Category) -> list[str]:
    if label in (Category.SPAM, Category.SCAM):
        return []
    missing = []
    if deal.budget_candidates:
        missing.append("confirmed budget (conflicting amounts)")
    elif deal.budget_amount is None:
        missing.append("budget")
    for name, present in (("deliverables", bool(deal.deliverables)), ("platforms", bool(deal.platforms)),
                          ("timeline", bool(deal.timeline)),
                          ("usage rights", bool(deal.usage_rights)),
                          ("brand", bool(deal.brand_name)), ("contact email", bool(deal.contact_email))):
        if not present:
            missing.append(name)
    return missing


def review_decision(c: Classification, risk: RiskResult, checks: list[QualityCheck],
                    missing: list[str]) -> list[str]:
    reasons = []
    if c.confidence < 0.6:
        reasons.append(f"Low confidence ({c.confidence:.0%})")
    review_at = risk.thresholds.get("review_at", 25)
    suspicious_at = risk.thresholds.get("suspicious_at", SCAM_RISK_THRESHOLD)
    if review_at <= risk.score < suspicious_at:
        reasons.append(f"Some risk signals ({risk.score}/100), below the scam threshold")
    reasons += [r for r in risk.review_reasons if r not in reasons
                and not r.startswith("Risk ")]
    if any(f.rule == "ai_instruction_injection" for f in risk.flags):
        reasons.append("Email contains text aimed at manipulating an AI")
    for chk in checks:
        if not chk.passed:
            reasons.append(f"Quality check failed: {chk.check}: {chk.detail}")
    if c.label in (Category.POTENTIAL_DEAL, Category.HIGH_VALUE) and len(missing) >= 3:
        reasons.append("Several key deal fields are missing")
    return reasons


# ---------------------------------------------------------------------------
# Pipeline entry point (multi-stage, timed, deterministic: zero LLM calls)
# ---------------------------------------------------------------------------

def llm_assist(email: EmailInput, deal: DealDetails,
               completer: Optional[llm.Completer]) -> tuple[DealDetails, str, int]:
    """Fill empty fields with grounded LLM output. Skipped (zero calls) unless a provider is
    configured, the email reads like a deal, and something is actually missing."""
    if completer is None:
        return deal, "rules only (no LLM provider configured)", 0
    if not DEAL_RE.search(email.body) or (SPAM_RE.search(email.body)
                                          and len(DEAL_RE.findall(email.body)) < 2):
        return deal, "rules only (not a deal email: LLM skipped)", 0
    missing = [f for f in llm.LLM_FIELDS if not getattr(deal, f)]
    values, status, calls = llm.assist_extraction(email.body, missing, completer)
    if values:
        update = dict(values)
        if "brand_name" in update:
            update["brand_source"] = "email_text"
        deal = deal.model_copy(update=update)
    return deal, status, calls


def decide_triage(c: Classification, risk: RiskResult, needs_review: bool) -> Triage:
    if c.label == Category.SPAM:
        return Triage.SPAM
    if c.label == Category.SCAM or risk.score >= risk.thresholds.get("review_at", 25):
        return Triage.SUSPICIOUS
    if needs_review:
        return Triage.UNCERTAIN
    return Triage.LEGITIMATE


def analyze(body: str, sender: Optional[str] = None, subject: Optional[str] = None,
            email_id: str = "email_1",
            completer: Optional[llm.Completer] = None,
            config: Optional[scoring.ScoringConfig] = None,
            today: Optional[date] = None) -> Analysis:
    """completer: inject an LLM function (used by tests); default is the configured provider.
    config/today: scoring settings and reference date; defaults are settings.json and today."""
    if not isinstance(body, str) or not body.strip():
        raise EmailInputError("Email body is empty.")
    t_start = time.perf_counter()
    timings: list[StageTiming] = []

    def timed(stage: str, fn, *args):
        t0 = time.perf_counter()
        result = fn(*args)
        timings.append(StageTiming(stage=stage, ms=round((time.perf_counter() - t0) * 1000, 3)))
        return result

    config = config or scoring.load_config()
    completer = completer or llm.get_completer()
    email = EmailInput(email_id=email_id, sender=sender, subject=subject,
                       body=body.strip()[:MAX_BODY_CHARS])
    deal = timed("extraction", extract_deal, email)
    deal, llm_status, llm_calls = timed("llm_assist", llm_assist, email, deal, completer)
    risk, ai_calls, ai_status = timed("scam_risk", risk_engine.assess, email, deal, config.risk,
                                      completer)
    llm_calls += ai_calls
    if ai_status:
        llm_status += f"; {ai_status}"
    intent, is_deal = timed("intent", detect_intent, email, deal, risk)
    classification = timed("classification", classify, email, deal, risk)
    classification.evidence = timed("evidence", collect_evidence, email, deal, risk,
                                    classification.label)
    warnings = validation_warnings(deal, classification.label)
    missing = missing_fields(deal, classification.label)
    deadline_check = check_deadlines(email)
    opportunity = timed("opportunity", scoring.evaluate, deal, email.body, email.sender,
                        risk.score, classification.label.value, missing,
                        not deadline_check.passed, config, today)
    date_asks = ([] if deadline_check.passed else
                 ["confirmation of the timeline (the dates in your email don't line up: "
                  + deadline_check.detail.lower() + ")"])
    reply = timed("response", draft_reply, email, deal, classification.label, config, date_asks)

    def run_checks() -> list[QualityCheck]:
        return [check_single_label(classification),
                check_extraction_grounded(email, deal),
                check_money(email, deal),
                deadline_check,
                check_reply_claims(reply.body, email.body + "\n" + "\n".join(
                    [replies._money(config.creator.min_rate, config.creator.currency)]
                    if config.creator.min_rate is not None else [])),
                check_reply_appropriate(classification.label, reply)]

    checks = timed("quality_control", run_checks)
    review = review_decision(classification, risk, checks, missing)
    ai_failed = "unavailable" in llm_status
    if ai_failed:
        review.append("AI assist failed: this result is rules-only; check it before relying on it")
    mode = "rules_fallback" if ai_failed else ("rules_plus_llm" if llm_calls else "rules_only")
    action = RECOMMENDED_ACTIONS[classification.label]
    if review and classification.label not in (Category.SPAM,):
        action = "Human review recommended. " + action

    return Analysis(
        email_id=email.email_id, triage=decide_triage(classification, risk, bool(review)),
        intent=intent, is_brand_deal=is_deal,
        classification=classification, deal=deal, risk=risk, opportunity=opportunity,
        warnings=warnings, missing_info=missing, needs_human_review=bool(review),
        review_reasons=review, recommended_action=action, reply=reply,
        quality_checks=checks, timings=timings,
        total_ms=round((time.perf_counter() - t_start) * 1000, 3), llm_calls=llm_calls,
        llm_status=llm_status, analysis_mode=mode,
    )


# ---------------------------------------------------------------------------
# Arena export (PROVISIONAL: replace the mapping with the official schema)
# ---------------------------------------------------------------------------

def to_arena_record(a: Analysis) -> dict:
    return {
        "email_id": a.email_id,
        "triage": a.triage.value,
        "classification": a.classification.label.value,
        "confidence": a.classification.confidence,
        "deal_details": a.deal.model_dump(),
        "opportunity_score": a.opportunity.score,
        "risk_score": a.risk.score,
        "risk_flags": [f.rule for f in a.risk.flags],
        "reply": {"subject": a.reply.subject, "body": a.reply.body},
    }


def write_answers(analyses: Iterable[Analysis], path: str | Path = "arena/answers.json") -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    records = sorted((to_arena_record(a) for a in analyses), key=lambda r: r["email_id"])
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
