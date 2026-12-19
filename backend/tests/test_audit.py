"""Competition-readiness audit scenarios, run through the real API.
LLM failures are SIMULATED (no real provider is configured in the test environment).
All data is fictional (example.com)."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import llm  # noqa: E402
from core import analyze  # noqa: E402
from main import app  # noqa: E402

S = "dana@kilnstudio.example.com"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "audit.db"))
    return TestClient(app, raise_server_exceptions=False)


def post(client, body, sender=S, subject="Collab"):
    return client.post("/api/analyze", json={"body": body, "sender": sender, "subject": subject})


# --- scenario coverage ---------------------------------------------------------

def test_legitimate_offer(client):
    r = post(client, "Hi Sam, Kiln Studio here. Budget: $3,000 for 1 YouTube integration. "
                     "Go-live date: May 1. Usage rights: 60 days organic.\n\nBest,\nDana Lee").json()
    a = r["analysis"]
    assert a["triage"] == "legitimate_opportunity" and a["opportunity"]["priority"] == "P1"
    assert a["reply"]["response_type"] == "interested"


def test_suspicious_message(client):
    a = post(client, "Dear creator, pay the $99 activation fee in gift cards within 24 hours.",
             sender="win@fastfame.example.com").json()["analysis"]
    assert a["triage"] == "suspicious_possible_scam"
    assert a["reply"]["response_type"] == "verify_before_proceeding"
    assert "not proof" in a["risk"]["statement"]


def test_spam(client):
    a = post(client, "Grow your followers with our SEO services. Click here. Unsubscribe.",
             sender="x@rankrise.example.com").json()["analysis"]
    assert a["triage"] == "spam" and a["reply"]["response_type"] == "no_reply"


def test_missing_budget(client):
    a = post(client, "Hi Sam, Kiln Studio here. We'd love 1 Instagram Reel for our mug launch. "
                     "Go-live date: May 1.\n\nThanks,\nDana").json()["analysis"]
    assert a["deal"]["budget_amount"] is None and "budget" in a["missing_info"]
    assert a["reply"]["response_type"] == "request_details" and "budget" in a["reply"]["body"]
    assert a["opportunity"]["score"] <= 55


def test_missing_deadline(client):
    a = post(client, "Hi Sam, Kiln Studio here. Budget: $3,000 for 1 YouTube integration.\n\n"
                     "Best,\nDana Lee").json()["analysis"]
    assert a["deal"]["deadlines"] == [] and "timeline" in a["missing_info"]
    f = next(x for x in a["opportunity"]["factors"] if x["name"] == "deadline_feasibility")
    assert f["status"] == "unknown"


@pytest.mark.parametrize("text,amount,currency", [
    ("$2.5k", 2500, "USD"), ("2,500 dollars", 2500, "USD"), ("USD 2500", 2500, "USD"),
    ("1.200 €", 1200, "EUR"), ("1.250,50 EUR", 1250.5, "EUR"), ("£900", 900, "GBP"),
    ("CA$2,000", 2000, "CAD"), ("A$1,800", 1800, "AUD"), ("$1,250.50", 1250.5, "USD"),
])
def test_unusual_compensation_formats(text, amount, currency):
    a = analyze(f"Kiln Studio here. Budget: {text} for 1 Instagram Reel.", sender=S)
    assert a.deal.budget_amount == pytest.approx(amount)
    assert a.deal.currency == currency
    assert all(q.passed for q in a.quality_checks if q.check in ("extraction_grounded", "financial_consistency"))


def test_budget_range_is_not_a_conflict():
    a = analyze("Kiln Studio here. Budget is $3,000-$5,000 for 1 Instagram Reel.", sender=S)
    assert a.deal.budget_text == "$3,000-$5,000" and a.deal.budget_amount == 3000
    assert a.deal.budget_candidates == []


def test_per_unit_rate_keeps_its_unit():
    a = analyze("Kiln Studio here. We pay $500 per post for 3 Instagram posts.", sender=S)
    assert a.deal.budget_text == "$500 per post" and a.deal.budget_amount == 500


@pytest.mark.parametrize("words,amount,currency", [
    ("two thousand dollars", 2000, "USD"), ("five hundred euros", 500, "EUR"),
    ("twenty-five hundred dollars", 2500, "USD"), ("three thousand pounds", 3000, "GBP"),
])
def test_amount_in_words_parsed_from_the_email(words, amount, currency):
    a = analyze(f"Kiln Studio here. Budget: {words} for 1 Instagram Reel.", sender=S)
    assert a.deal.budget_amount == amount and a.deal.currency == currency
    assert a.deal.budget_text == words
    assert all(q.passed for q in a.quality_checks if q.check == "extraction_grounded")


def test_unparseable_words_stay_empty():
    a = analyze("Kiln Studio here. Budget: a generous amount for 1 Instagram Reel.", sender=S)
    assert a.deal.budget_amount is None and "budget" in a.missing_info


def test_crypto_token_amount_has_no_iso_currency():
    a = analyze("Zentro Wallet here. Budget 4,000 USDT, paid to your wallet address.", sender=S)
    assert a.deal.budget_amount == 4000 and a.deal.currency is None
    assert a.deal.budget_text == "4,000 USDT"
    assert a.triage.value == "suspicious_possible_scam"


def test_overpayment_cheque_is_not_reported_as_pay():
    a = analyze("Lakeview Studio here. We will mail you a check for $3,000. Keep $1,000 as your fee and "
                "wire the rest to our designer.", sender="office@lakeviewstudio.example.com")
    assert a.deal.budget_amount is None and set(a.deal.budget_candidates) == {"$3,000", "$1,000"}
    assert a.triage.value == "suspicious_possible_scam"


@pytest.mark.parametrize("phrase", ["the first week of May", "late June", "end of the month",
                                    "tomorrow", "next week"])
def test_vague_deadlines_recognised(phrase):
    a = analyze(f"Kiln Studio here. Budget: $900 for 1 Instagram Reel, posted {phrase}.", sender=S)
    assert any(phrase.lower() in d.lower() for d in a.deal.deadlines)


def test_duplicate_email(client):
    body = "Hi Sam, Kiln Studio here. Budget: $3,000 for 1 YouTube integration."
    first, second = post(client, body).json(), post(client, body).json()
    assert second["duplicate_of"] == first["id"] and second["analysis"]["needs_human_review"]


@pytest.mark.parametrize("payload", [
    {}, {"body": 123}, {"body": None}, {"body": "x" * 60_000}, {"body": "ok", "sender": "y" * 400},
    {"body": "ok", "email_id": "z" * 200},
])
def test_invalid_input_rejected(client, payload):
    assert client.post("/api/analyze", json=payload).status_code == 422


def test_non_json_request_rejected(client):
    r = client.post("/api/analyze", content=b"not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


@pytest.mark.parametrize("body", ["", " ", "\n\t  \n"])
def test_empty_email_rejected(client, body):
    r = client.post("/api/analyze", json={"body": body})
    assert r.status_code == 422 and "empty" in r.json()["detail"].lower()


def test_nothing_stored_on_invalid_input(client):
    client.post("/api/analyze", json={"body": "  "})
    assert client.get("/api/analyses").json() == []


# --- simulated LLM service failures through the API ------------------------------

@pytest.mark.parametrize("failure", ["timeout", "auth", "garbage", "invented_facts"])
def test_llm_failures_fall_back_to_rules(client, monkeypatch, failure):
    def completer(system, user):
        if failure == "timeout":
            raise TimeoutError
        if failure == "auth":
            raise PermissionError("401")
        if failure == "garbage":
            return "Sure! Here's the info you wanted :)"
        # invented facts: values that are not in the email
        if "observations" in system:
            return json.dumps({"observations": [{"quote": "wire $9,000 now", "concern": "made up"}]})
        if "rewrite" in system.lower():
            return json.dumps({"subject": "Re", "body": "We accept! Our rate is $9,999.\n\nSam"})
        return json.dumps({"brand_name": "Totally Real Brand", "timeline": "next Tuesday"})

    monkeypatch.setattr(llm, "get_completer", lambda: completer)
    body = ("hey sam!! we're the team behind northwind bikes and want a sponsored video for our "
            "spring ride series. budget $2,500 for 1 YouTube video. thx")
    rec = client.post("/api/analyze", json={"body": body})
    assert rec.status_code == 201
    a = rec.json()["analysis"]
    assert a["deal"]["brand_name"] != "Totally Real Brand"
    assert a["deal"]["timeline"] != "next Tuesday"
    assert all(q["passed"] for q in a["quality_checks"] if q["check"] == "extraction_grounded")
    regen = client.post(f"/api/analyses/{rec.json()['id']}/drafts", json={"response_type": "interested"})
    assert regen.status_code == 201
    d = regen.json()
    assert d["source"] == "template" and "$9,999" not in d["body"]


# --- regressions from the judge-simulation scenarios ----------------------------------

def test_low_budget_offer_is_low_priority():
    a = analyze("Hi Sam, Novabrew Coffee here. We can offer $150 for 1 Instagram Story.\n\nThanks,\nLeo",
                sender="leo@novabrew.example.com")
    assert a.classification.label.value == "low_value"
    assert a.opportunity.priority in ("P3", "P4")
    assert a.reply.response_type.value in ("polite_decline", "counteroffer")


def test_fee_charged_to_creator_is_not_compensation():
    a = analyze("Dear creator, to receive your $9,000 sponsorship please pay the $99 processing fee "
                "by gift cards today.", sender="pay@fastfame.example.com")
    assert a.deal.budget_candidates == []
    assert all(q.passed for q in a.quality_checks if q.check == "financial_consistency")
    assert a.triage.value == "suspicious_possible_scam"


def test_deadline_conflict_reply_asks_to_confirm_dates():
    a = analyze("Hi Sam, Alex from Orbit Audio. Budget: $2,000 for 1 TikTok video. Draft due March 20. "
                "Go-live date: March 10.\n\nAlex", sender="alex@orbitaudio.example.com")
    assert a.reply.response_type.value == "request_details"
    assert "timeline" in a.reply.body and "don't line up" in a.reply.body
    assert all(q.passed for q in a.quality_checks if q.check == "reply_claims_supported")


def test_vague_inquiry_gets_questions_not_a_decline():
    a = analyze("Hi! Big fan. We have something exciting to share, can we hop on a call?",
                sender="mia@nimbusco.example.com")
    assert a.reply.response_type.value == "request_details"
    assert a.triage.value == "uncertain_needs_review"
