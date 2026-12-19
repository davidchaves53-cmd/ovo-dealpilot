"""Tests for evidence, uncertainty handling, opportunity scoring and quality control.
All emails are fictional."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import EmailInputError, analyze, check_reply_claims  # noqa: E402
from main import app  # noqa: E402
from schemas import Category, ResponseType  # noqa: E402

LEGIT = """Hi Sam,

I'm Priya from Lumen Skincare. We're planning a product launch campaign.
Deliverables: 2 Instagram Reels and 3 Instagram Stories
Budget: $4,500
Draft due March 8.
Go-live date: March 15
Usage rights: 30 days of paid usage on our brand channels.

Best,
Priya Shah
"""
SPAM = "Grow your followers fast with our SEO services and backlinks. Click here. Unsubscribe."
SUSPICIOUS = ("Hi! Partnership with Glowup Labs. Budget $800 for 1 Instagram post. "
              "Reply ASAP and message me on WhatsApp. Details: bit.ly/glw-deal")
AMBIGUOUS = "Hey, loved your last video. Are you open to working together sometime?"
NO_PAY = ("Hi Sam, Mira from Fernway Tea here. We'd love a campaign with 2 TikTok videos "
          "about our new blend. Go-live date: April 3.\n\nThanks,\nMira")
CONFLICT = ("Hi Sam, Alex from Orbit Audio here. Our budget is $2,000 for 1 TikTok video. "
            "Actually we can offer $5,000 total if you add usage rights. "
            "Draft due March 20. Go-live date: March 10.\n\nThanks,\nAlex")
MIXED_CURRENCY = "Campaign with Kiln Studio: budget $1,500 for 1 Instagram Reel, or €1,400 if paid in EU."
BAD_DATE = "Campaign with Kiln Studio, 1 Instagram Reel, budget $1,500. Go-live date: February 31."


def checks(a):
    return {q.check: q for q in a.quality_checks}


# --- legitimate ------------------------------------------------------------

def test_legit_offer_full_pipeline():
    a = analyze(LEGIT, sender="priya@lumenskincare.example.com")
    assert a.intent == "brand_collaboration_offer" and a.is_brand_deal
    assert a.classification.label == Category.HIGH_VALUE
    assert a.opportunity.score >= 90 and a.opportunity.band == "excellent"
    assert abs(sum(f.contribution for f in a.opportunity.factors) - a.opportunity.value_score) <= 0.5
    assert a.opportunity.priority == "P1"
    assert a.deal.currency == "USD"
    assert all(q.passed for q in a.quality_checks), [q for q in a.quality_checks if not q.passed]
    assert not a.needs_human_review
    assert a.missing_info == []


def test_evidence_quotes_come_from_the_email():
    for text in (LEGIT, SPAM, SUSPICIOUS, CONFLICT):
        a = analyze(text)
        assert a.classification.evidence, text
        squashed = " ".join(text.split())
        for e in a.classification.evidence:
            assert e.quote in squashed, (e.signal, e.quote)


def test_confidence_is_labelled_heuristic():
    a = analyze(LEGIT)
    assert "not statistically calibrated" in a.classification.confidence_method
    assert 0 < a.classification.confidence < 1


# --- spam / suspicious -----------------------------------------------------

def test_spam_scores_zero():
    a = analyze(SPAM)
    assert a.classification.label == Category.SPAM
    assert a.opportunity.score == 0
    assert a.intent == "marketing_or_spam"


def test_suspicious_below_scam_threshold_goes_to_human_review():
    a = analyze(SUSPICIOUS)
    assert 25 <= a.risk.score < 50
    assert a.classification.label != Category.SCAM
    assert a.needs_human_review
    assert any("risk signals" in r for r in a.review_reasons)
    assert a.recommended_action.startswith("Human review recommended")


# --- uncertainty -----------------------------------------------------------

def test_ambiguous_message_requests_details_and_review():
    a = analyze(AMBIGUOUS)
    assert a.classification.confidence < 0.6
    assert a.needs_human_review
    assert {"budget", "deliverables"} <= set(a.missing_info)
    assert a.reply.response_type == ResponseType.REQUEST_DETAILS


def test_missing_compensation_is_not_guessed():
    a = analyze(NO_PAY, sender="mira@fernway.example.com")
    assert a.deal.budget_amount is None and a.deal.budget_text is None
    assert "budget" in a.missing_info
    comp = next(f for f in a.opportunity.factors if f.name == "compensation")
    assert comp.status == "unknown" and comp.score is None
    assert "budget" in a.reply.body.lower()
    assert "$" not in a.reply.body


def test_conflicting_budget_is_reported_not_picked():
    a = analyze(CONFLICT, sender="alex@orbitaudio.example.com")
    assert a.deal.budget_amount is None
    assert a.deal.budget_candidates == ["$2,000", "$5,000"]
    assert not checks(a)["financial_consistency"].passed
    assert not checks(a)["deadline_consistency"].passed  # draft due after go-live
    assert a.needs_human_review
    assert a.opportunity.score < 70
    assert "$2,000" in a.reply.body and "$5,000" in a.reply.body  # asks which one


def test_mixed_currency_flagged():
    a = analyze(MIXED_CURRENCY)
    assert not checks(a)["financial_consistency"].passed
    assert "Mixed currencies" in checks(a)["financial_consistency"].detail


def test_impossible_date_flagged():
    assert not checks(analyze(BAD_DATE))["deadline_consistency"].passed


# --- invalid inputs --------------------------------------------------------

@pytest.mark.parametrize("bad", ["", "  \n\t ", None, 12345])
def test_invalid_inputs_rejected(bad):
    with pytest.raises(EmailInputError):
        analyze(bad)


def test_oversized_input_is_truncated_not_crashed():
    a = analyze("Campaign with Kiln Studio. " * 5000)
    assert a.classification.label is not None


# --- unsupported AI claims -------------------------------------------------

def test_fabricated_reply_claims_are_caught():
    fake = "Great news, we accept! Our rate is $10,000 and we'll post on April 2."
    result = check_reply_claims(fake, LEGIT)
    assert not result.passed
    assert "$10,000" in result.detail
    assert "we accept" in result.detail


def test_generated_replies_pass_their_own_claim_check():
    for text in (LEGIT, SPAM, SUSPICIOUS, AMBIGUOUS, NO_PAY, CONFLICT):
        assert checks(analyze(text))["reply_claims_supported"].passed, text


def test_scam_reply_never_agrees():
    scam = ("Dear creator, pay the $150 onboarding fee in Bitcoin within 24 hours "
            "to unlock your $12,000 deal.")
    a = analyze(scam)
    assert a.classification.label == Category.SCAM
    assert checks(a)["reply_appropriate"].passed
    assert a.reply.response_type in (ResponseType.VERIFY, ResponseType.NO_REPLY)


# --- performance -----------------------------------------------------------

def test_stages_are_timed_and_no_llm_calls():
    a = analyze(LEGIT)
    stages = [t.stage for t in a.timings]
    assert stages[:5] == ["extraction", "llm_assist", "scam_risk", "intent", "classification"]
    assert "quality_control" in stages
    assert a.llm_calls == 0
    assert 0 < a.total_ms < 500  # generous bound; typical runs are ~1 ms


# --- duplicates (API) ------------------------------------------------------

def test_duplicate_email_flagged(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "dup.db"))
    client = TestClient(app)
    first = client.post("/api/analyze", json={"body": LEGIT}).json()
    second = client.post("/api/analyze", json={"body": "  " + LEGIT.upper()}).json()
    assert first["duplicate_of"] is None
    assert second["duplicate_of"] == first["id"]
    assert second["analysis"]["needs_human_review"]
