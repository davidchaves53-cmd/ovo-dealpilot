"""Opportunity evaluation: factors, weights, creator fit, deadlines, priority, edge cases.
A fixed 'today' keeps deadline tests deterministic. All emails are fictional."""
import sys
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import analyze  # noqa: E402
from scoring import CreatorProfile, ScoringConfig, ScoringWeights, load_config  # noqa: E402

TODAY = date(2026, 12, 18)
DEFAULT = ScoringConfig()

STRONG = """Hi Sam,
I'm Priya from Lumen Skincare. We're planning a product launch campaign for our SPF serum.
Deliverables: 2 Instagram Reels and 1 Instagram Story
Budget: $4,500
Draft due March 8.
Go-live date: March 15
Usage rights: 30 days of paid usage.

Best,
Priya Shah
"""
SENDER = "priya@lumenskincare.example.com"


def ev(body=STRONG, sender=SENDER, config=DEFAULT, today=TODAY):
    return analyze(body, sender=sender, config=config, today=today).opportunity


def factor(e, name):
    return next(f for f in e.factors if f.name == name)


# --- structure and explainability --------------------------------------------

def test_strong_deal_is_p1_with_full_explanation():
    e = ev()
    assert e.priority == "P1" and e.priority_label == "Pursue now"
    assert e.score >= 85 and e.value_score == e.score  # no risk, so no adjustment
    assert e.risk_multiplier == 1.0
    assert all(f.explanation for f in e.factors)
    assert "not an official OVO Arena score" in e.note
    assert e.next_step.startswith("Reply today")


def test_contributions_add_up_to_value_score():
    e = ev()
    assert abs(sum(f.contribution for f in e.factors) - e.value_score) <= 0.5


# --- value vs risk kept separate --------------------------------------------

def test_risk_reduces_final_score_but_not_value():
    risky = STRONG + "\nPlease reply ASAP and message me on WhatsApp.\n"
    calm, hot = ev(), ev(risky)
    assert hot.risk_score > 0
    assert hot.risk_multiplier < 1
    assert hot.score < hot.value_score
    assert abs(hot.value_score - calm.value_score) <= 3  # deal terms unchanged


def test_scam_is_p4_even_if_terms_look_rich():
    scam = ("Dear creator, you won a $20,000 ambassador deal. Pay the $200 activation fee "
            "in Bitcoin within 24 hours.")
    e = ev(scam, sender=None)
    assert e.priority == "P4"
    assert "Do not pay" in e.next_step


def test_spam_scores_zero():
    e = ev("Grow your followers with our SEO services. Click here. Unsubscribe.", sender=None)
    assert e.score == 0 and e.priority == "P4"


# --- missing / incomplete information ----------------------------------------

def test_missing_compensation_is_unknown_and_capped():
    body = STRONG.replace("Budget: $4,500\n", "")
    e = ev(body)
    comp = factor(e, "compensation")
    assert comp.status == "unknown" and comp.score is None and comp.contribution == 0
    assert e.score <= 55
    assert any("No confirmed compensation" in c for c in e.caps_applied)
    assert e.coverage < 1


def test_conflicting_amounts_are_not_scored():
    body = STRONG.replace("Budget: $4,500", "Budget: $2,000. We can offer $6,000 total")
    comp = factor(ev(body), "compensation")
    assert comp.status == "unknown" and "Conflicting" in comp.explanation


def test_bare_inquiry_has_low_coverage_and_low_priority():
    e = ev("Hey, are you open to working together sometime?", sender=None)
    assert e.coverage < 0.5
    assert e.priority in ("P3", "P4")
    assert e.score < 40


# --- creator compatibility (never invented) ----------------------------------

def test_creator_fit_unknown_without_profile():
    fit = factor(ev(), "creator_fit")
    assert fit.status == "unknown" and "No creator profile" in fit.explanation


def test_creator_fit_with_matching_profile():
    cfg = ScoringConfig(creator=CreatorProfile(platforms=["Instagram"], niches=["skincare"]))
    fit = factor(ev(config=cfg), "creator_fit")
    assert fit.status == "scored" and fit.score == 100


def test_creator_fit_wrong_platform():
    cfg = ScoringConfig(creator=CreatorProfile(platforms=["YouTube"]))
    assert factor(ev(config=cfg), "creator_fit").score == 0


def test_excluded_keyword_zeroes_fit():
    cfg = ScoringConfig(creator=CreatorProfile(platforms=["Instagram"],
                                               excluded_keywords=["serum"]))
    fit = factor(ev(config=cfg), "creator_fit")
    assert fit.score == 0 and "serum" in fit.explanation


def test_min_rate_drives_compensation():
    low = ScoringConfig(creator=CreatorProfile(min_rate=10_000))
    high = ScoringConfig(creator=CreatorProfile(min_rate=2_000))
    assert factor(ev(config=low), "compensation").score == 10    # 0.45x minimum
    assert factor(ev(config=high), "compensation").score == 100  # 2.25x minimum


# --- campaign requirements ---------------------------------------------------

def test_heavy_terms_lower_requirements_score():
    heavy = STRONG.replace("Usage rights: 30 days of paid usage.",
                           "Usage rights: perpetual, with 12 months exclusivity.")
    assert factor(ev(heavy), "campaign_requirements").score <= 55
    assert factor(ev(), "campaign_requirements").score == 100


# --- deadline feasibility ----------------------------------------------------

def test_tight_deadline_scores_low():
    tight = STRONG.replace("Draft due March 8.", "Draft due Dec 20.").replace(
        "Go-live date: March 15", "Go-live date: Dec 22")
    f = factor(ev(tight), "deadline_feasibility")
    assert f.score == 40 and "2 day" in f.explanation


def test_relaxed_deadline_scores_high():
    f = factor(ev(), "deadline_feasibility")
    assert f.score == 100


def test_conflicting_dates_penalised():
    bad = STRONG.replace("Draft due March 8.", "Draft due March 20.")
    assert factor(ev(bad), "deadline_feasibility").score == 30


# --- configurable weights ----------------------------------------------------

def test_weights_change_the_score():
    comp_only = ScoringConfig(weights=ScoringWeights(
        compensation=100, creator_fit=0, campaign_requirements=0, deadline_feasibility=0,
        brand_credibility=0, completeness=0))
    e = ev(config=comp_only)
    assert e.value_score == factor(e, "compensation").score == 80


def test_all_zero_weights_rejected():
    with pytest.raises(ValidationError):
        ScoringWeights(compensation=0, creator_fit=0, campaign_requirements=0,
                       deadline_feasibility=0, brand_credibility=0, completeness=0)


def test_negative_weight_rejected():
    with pytest.raises(ValidationError):
        ScoringWeights(compensation=-5)


def test_settings_file_round_trip_and_corrupt_fallback(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setenv("DEALPILOT_SETTINGS", str(path))
    assert load_config() == ScoringConfig()  # no file yet: defaults
    path.write_text('{"weights": {"compensation": 50}, "creator": {"platforms": ["TikTok"]}}')
    cfg = load_config()
    assert cfg.weights.compensation == 50 and cfg.creator.platforms == ["TikTok"]
    path.write_text("{not json")
    assert load_config() == ScoringConfig()


# --- settings API -------------------------------------------------------------

def test_settings_api_rescores_stored_emails(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from main import app
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "s.db"))
    client = TestClient(app)
    created = client.post("/api/analyze", json={"body": STRONG, "sender": SENDER}).json()
    assert created["analysis"]["opportunity"]["factors"][1]["status"] == "unknown"

    profile = {"weights": ScoringWeights().model_dump(),
               "creator": {"platforms": ["YouTube"], "niches": [], "min_rate": None,
                           "currency": "USD", "excluded_keywords": []}}
    r = client.put("/api/settings", json=profile)
    assert r.status_code == 200 and r.json()["rescored"] == 1
    assert client.get("/api/settings").json()["creator"]["platforms"] == ["YouTube"]

    after = client.get(f"/api/analyses/{created['id']}").json()["analysis"]["opportunity"]
    fit = next(f for f in after["factors"] if f["name"] == "creator_fit")
    assert fit["status"] == "scored" and fit["score"] == 0  # Instagram deal, YouTube creator


def test_settings_api_rejects_bad_weights():
    from fastapi.testclient import TestClient
    from main import app
    bad = {"weights": {"compensation": -1}, "creator": {}}
    assert TestClient(app).put("/api/settings", json=bad).status_code == 422


def test_gifted_offer_is_never_above_p3():
    body = ("Hi Sam! Mira from Fernway Tea. We'd love to send you a gifted box in exchange for an "
            "Instagram Story. No budget, product only.\n\nWarmly,\nMira")
    e = ev(body, sender="hello@fernwaytea.example.com")
    assert e.priority in ("P3", "P4")


@pytest.mark.parametrize("phrase", ["no exclusivity", "non-exclusive", "without any exclusivity",
                                    "not perpetual"])
def test_negated_contract_terms_are_not_penalised(phrase):
    body = STRONG.replace("Usage rights: 30 days of paid usage.", f"Usage rights: 30 days, {phrase}.")
    f = factor(ev(body), "campaign_requirements")
    assert f.score == 100, f.explanation
