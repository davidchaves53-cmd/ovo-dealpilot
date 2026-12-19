"""Fraud-risk module: indicator families, severity tiers, false-positive protections,
thresholds, links never opened, optional AI review. All emails and domains are fictional."""
import json
import sys
import urllib.request
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import analyze  # noqa: E402
from risk import analyze_links  # noqa: E402
from schemas import Category, Triage  # noqa: E402
from scoring import RiskConfig, ScoringConfig  # noqa: E402

LEGIT = """Hi Sam,
I'm Priya from Lumen Skincare. We're planning a product launch campaign.
Deliverables: 2 Instagram Reels
Budget: $4,500
Go-live date: March 15
Usage rights: 30 days of paid usage.

Best,
Priya Shah
"""
LEGIT_SENDER = "priya@lumenskincare.example.com"


def run(body, sender=None, risk=None, completer=None):
    cfg = ScoringConfig(risk=risk or RiskConfig())
    return analyze(body, sender=sender, config=cfg, completer=completer)


def rules(a):
    return {f.rule for f in a.risk.flags}


# --- each indicator family --------------------------------------------------

@pytest.mark.parametrize("text,rule,category", [
    ("Pay the $99 registration fee to join the campaign.", "upfront_fee", "upfront_payment"),
    ("Buy the product first and you'll be reimbursed after posting.", "pay_to_participate",
     "upfront_payment"),
    ("Please confirm your Instagram password so we can schedule posts.", "credential_request",
     "credentials"),
    ("We'll overpay by $500, just refund the difference.", "overpayment_refund", "unusual_payment"),
    ("Payment will be sent in USDT to your wallet address.", "crypto_payment", "unusual_payment"),
    ("We pay by gift cards only.", "untraceable_payment", "unusual_payment"),
    ("Final notice: reply within 24 hours or lose the deal.", "urgency_pressure", "pressure"),
    ("I am the official representative of the brand.", "official_claim", "impersonation"),
])
def test_text_indicators(text, rule, category):
    a = run(text)
    flag = next(f for f in a.risk.flags if f.rule == rule)
    assert flag.category == category and flag.explanation and flag.evidence


def test_suspicious_links_parsed_not_opened(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("A link was opened")
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    body = ("Campaign details here: bit.ly/abc123 and http://192.168.4.20/brief "
            "or [lumenskincare.com](https://lumen-rewards.xyz/login)")
    a = run(body, sender="team@lumen-rewards.example.com")
    assert all(lk.opened is False for lk in a.risk.links)
    assert {"suspicious_link", "link_text_mismatch"} <= rules(a)
    issues = " ".join(i for lk in a.risk.links for i in lk.issues)
    assert "shortened" in issues and "raw IP" in issues and "link text shows" in issues


def test_link_parser_flags():
    links = analyze_links("see https://xn--lmen-qra.example.com, http://user@login.example.com/x "
                          "and https://promo-offer.xyz/deal", None)
    issues = [i for lk in links for i in lk.issues]
    assert any("punycode" in i for i in issues)
    assert any("'@'" in i for i in issues)
    assert any("top-level domain" in i for i in issues)
    assert any("http" in i for i in issues)


def test_lookalike_domain_is_impersonation():
    a = run(LEGIT, sender="priya@lumensk1ncare.example.com")
    flag = next(f for f in a.risk.flags if f.rule == "lookalike_domain")
    assert flag.category == "impersonation"


def test_brand_domain_mismatch_without_agency():
    a = run(LEGIT, sender="priya@quickpromos.example.com")
    assert "brand_domain_mismatch" in rules(a)


def test_agency_sender_is_not_a_mismatch():
    body = LEGIT.replace("I'm Priya from Lumen Skincare.",
                         "I'm Priya at Brightline, an agency writing on behalf of Lumen Skincare.")
    assert "brand_domain_mismatch" not in rules(run(body, sender="priya@brightline.example.com"))


def test_reply_to_other_address():
    body = LEGIT + "\nPlease reply to lumen.collabs@freemail.example.com instead.\n"
    assert "reply_to_other_address" in rules(run(body, sender=LEGIT_SENDER))


def test_missing_company_information():
    a = run("Hi, interested in a paid post? Let me know.")
    assert {"no_brand_identified", "no_named_contact"} <= rules(a)


# --- severity tiers and false-positive protections ---------------------------

def test_legit_deal_is_low_risk():
    a = run(LEGIT, sender=LEGIT_SENDER)
    assert a.risk.level == "low" and a.risk.score < 25
    assert a.triage == Triage.LEGITIMATE


def test_weak_signals_alone_never_reach_suspicious():
    body = ("Dear creator, URGENT, limited time! Message me on WhatsApp ASAP. "
            "Partnership with our brand. Visit www.promo-offer.xyz")
    a = run(body, sender="deals@freemail.example.com")
    assert a.risk.strong_indicators == 0
    assert a.risk.score < 50
    assert a.classification.label != Category.SCAM
    assert a.risk.level in ("low", "medium")


def test_urgency_in_legit_email_is_dampened():
    body = LEGIT + "\nThe launch is soon, so please reply ASAP.\n"
    a = run(body, sender=LEGIT_SENDER)
    flag = next(f for f in a.risk.flags if f.rule == "urgency_pressure")
    assert flag.points < 15
    assert any("halved" in p for p in a.risk.protections_applied)
    assert a.risk.level == "low"


def test_negated_phrases_do_not_trigger():
    body = LEGIT + ("\nWe never ask creators for a registration fee, and we will not ask for "
                    "your password.\n")
    a = run(body, sender=LEGIT_SENDER)
    assert "upfront_fee" not in rules(a) and "credential_request" not in rules(a)
    assert any("negated" in p for p in a.risk.protections_applied)


def test_trusted_domain_skips_identity_checks():
    cfg = RiskConfig(trusted_domains=["quickpromos.example.com"])
    a = run(LEGIT, sender="priya@quickpromos.example.com", risk=cfg)
    assert "brand_domain_mismatch" not in rules(a)
    assert any("trusted" in p for p in a.risk.protections_applied)


def test_strong_indicator_in_legit_email_goes_to_review_not_auto_reject():
    body = LEGIT + "\nBefore we start, please pay the $50 onboarding fee.\n"
    a = run(body, sender=LEGIT_SENDER)
    assert a.risk.strong_indicators == 1
    assert a.risk.needs_review
    assert any("verify with the brand" in r for r in a.risk.review_reasons)
    assert a.risk.level in ("medium", "high")  # flagged, but not "critical"


def test_classic_scam_is_critical_with_evidence():
    body = ("Dear creator, you were selected for a $12,000 deal! Pay the $150 activation fee in "
            "Bitcoin within 24 hours. Message our manager on WhatsApp.")
    a = run(body)
    assert a.risk.level == "critical" and a.risk.strong_indicators >= 2
    assert a.classification.label == Category.SCAM
    assert all(f.evidence for f in a.risk.flags)


def test_never_states_confirmed_fraud():
    body = "Pay the $150 activation fee in Bitcoin. Send your bank login and password."
    a = run(body)
    text = json.dumps(a.model_dump(mode="json")).lower()
    assert "confirmed fraud" not in text.replace("never marks an email as confirmed fraud", "")
    assert "not proof" in a.risk.statement


# --- configurable thresholds ---------------------------------------------------

def test_thresholds_change_the_level():
    body = "Hi, Glowup Labs here. Budget $800 for 1 Instagram post. Reply ASAP via WhatsApp: bit.ly/x1"
    default = run(body)
    strict = run(body, risk=RiskConfig(review_at=10, suspicious_at=20, high_at=30))
    assert default.risk.thresholds["review_at"] == 25
    assert strict.risk.thresholds["suspicious_at"] == 20
    order = ["low", "medium", "high", "critical"]
    assert order.index(strict.risk.level) >= order.index(default.risk.level)


def test_thresholds_must_ascend():
    with pytest.raises(ValidationError):
        RiskConfig(review_at=60, suspicious_at=50, high_at=75)


# --- optional AI review ----------------------------------------------------------

def fake_ai(payload):
    calls = []

    def completer(system, user):
        calls.append(system)
        if "observations" in system:
            return json.dumps(payload)
        return "{}"  # extraction assist: nothing
    completer.calls = calls  # type: ignore[attr-defined]
    return completer


AMBIGUOUS_RISK = ("Hi, Glowup Labs here. Budget $800 for 1 Instagram post. "
                  "Reply ASAP and message me on WhatsApp. Our payment app is new.")


def test_ai_adds_only_quoted_observations():
    c = fake_ai({"observations": [
        {"quote": "Our payment app is new", "concern": "unfamiliar payment method"},
        {"quote": "send us your passport", "concern": "invented quote"}]})
    base = run(AMBIGUOUS_RISK)
    a = run(AMBIGUOUS_RISK, completer=c)
    ai = [f for f in a.risk.flags if f.source == "ai"]
    assert len(ai) == 1 and ai[0].evidence == "Our payment app is new"
    assert "dropped 1" in a.llm_status
    assert a.risk.score > base.risk.score
    assert a.risk.score < 50  # AI alone can't make it "suspicious"


def test_ai_not_called_for_clear_cases():
    c = fake_ai({"observations": []})
    run(LEGIT, sender=LEGIT_SENDER, completer=c)
    assert not any("observations" in s for s in c.calls)


def test_ai_failure_keeps_rule_result():
    def broken(system, user):
        if "observations" in system:
            raise TimeoutError
        return "{}"
    base = run(AMBIGUOUS_RISK)
    a = run(AMBIGUOUS_RISK, completer=broken)
    assert a.risk.score == base.risk.score
    assert "AI risk review unavailable" in a.llm_status


def test_brand_from_domain_does_not_vouch_for_itself():
    body = "Hi Sam, quick paid collab? 1 Instagram Reel, budget $900.\n\nBest,\nKai"
    a = run(body, sender="kai@novabrand.example.com")
    assert a.deal.brand_source == "sender_domain"
    cred = next(f for f in a.opportunity.factors if f.name == "brand_credibility")
    assert "matches brand" not in cred.explanation


def test_impersonation_demo_catches_lookalike():
    body = ("Hi Sam,\n\nI'm Priya, official representative of Lumen Skincare. Ambassador program: "
            "3 Instagram Reels, budget $3,000.\nPlease log in to confirm: "
            "[lumenskincare.com](https://lumen-rewards.xyz/login)\n"
            "For faster replies, email lumen.collabs@freemail.example.com.\n\nBest,\nPriya")
    a = run(body, sender="priya@lumensk1ncare.example.com")
    assert a.deal.brand_name == "Lumen Skincare"
    assert {"lookalike_domain", "link_text_mismatch", "reply_to_other_address"} <= rules(a)
    assert a.triage == Triage.SUSPICIOUS
