"""Reply generation: types, tones, counteroffers, LLM validation, drafts API.
All emails, names and domains are fictional."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import llm  # noqa: E402
import replies  # noqa: E402
from core import OVERCLAIM_RE, analyze  # noqa: E402
from main import app  # noqa: E402
from schemas import Category, ResponseType  # noqa: E402
from scoring import CreatorProfile, ScoringConfig  # noqa: E402

LEGIT = """Hi Sam,
I'm Priya from Lumen Skincare. Product launch campaign.
Deliverables: 2 Instagram Reels
Budget: $1,500
Go-live date: March 15
Usage rights: 30 days of paid usage.

Best,
Priya Shah
"""
NO_BUDGET = ("Hi Sam, Jordan from Peakline Outdoor. We'd love to collaborate on a campaign with "
             "1 YouTube integration. Let us know your rates!\n\nThanks,\nJordan")
SCAM = "Dear creator, pay the $150 activation fee in Bitcoin within 24 hours to unlock $12,000."


def gen(body, rtype=None, tone="professional", name=None, rate=None, completer=None):
    a = analyze(body, sender="x@lumenskincare.example.com")
    return replies.generate("Collab", body, a.deal, a.classification.label, rtype, tone, name,
                            rate, "USD", completer), a


# --- templates ---------------------------------------------------------------

@pytest.mark.parametrize("tone", replies.TONES)
@pytest.mark.parametrize("rtype", [ResponseType.INTERESTED, ResponseType.REQUEST_DETAILS,
                                   ResponseType.COUNTEROFFER, ResponseType.DECLINE])
def test_every_type_and_tone_is_valid_and_never_commits(rtype, tone):
    d, _ = gen(LEGIT, rtype, tone, name="Sam Rivera", rate=2500)
    assert d.response_type == rtype and d.tone == tone and d.source == "template"
    assert all(c.passed for c in d.checks), [c for c in d.checks if not c.passed]
    assert not OVERCLAIM_RE.search(d.body)
    assert d.body.endswith("Sam Rivera")


def test_tones_read_differently():
    bodies = {t: gen(LEGIT, ResponseType.INTERESTED, t)[0].body for t in replies.TONES}
    assert len(set(bodies.values())) == 3
    assert "!" in bodies["friendly"]
    assert len(bodies["concise"]) < len(bodies["professional"])


def test_positive_reply_asks_for_contract_instead_of_accepting():
    d, _ = gen(LEGIT, ResponseType.INTERESTED)
    assert "contract" in d.body and "before confirming" in d.body


def test_only_verified_facts_used():
    d, _ = gen(LEGIT, ResponseType.INTERESTED)
    assert "Lumen Skincare" in d.body and "2 Instagram Reels" in d.body
    d2, _ = gen(NO_BUDGET, ResponseType.REQUEST_DETAILS)
    assert "$" not in d2.body and "budget" in d2.body


def test_missing_creator_name_leaves_blank():
    d, _ = gen(LEGIT, ResponseType.INTERESTED)
    assert d.placeholders == ["[Your name]"]


# --- counteroffers -------------------------------------------------------------

def test_counteroffer_quotes_saved_rate():
    d, _ = gen(LEGIT, ResponseType.COUNTEROFFER, rate=2500)
    assert "$2,500" in d.body and "$1,500" in d.body
    assert next(c for c in d.checks if c.check == "reply_claims_supported").passed


def test_counteroffer_without_rate_leaves_blank_not_invented():
    d, _ = gen(LEGIT, ResponseType.COUNTEROFFER)
    assert "[your rate]" in d.body and "[your rate]" in d.placeholders
    assert "$1,500" in d.body and d.body.count("$") == 1


def test_offer_below_rate_defaults_to_counteroffer():
    cfg = ScoringConfig(creator=CreatorProfile(min_rate=3000, display_name="Sam"))
    a = analyze(LEGIT, sender="x@lumenskincare.example.com", config=cfg)
    assert a.reply.response_type == ResponseType.COUNTEROFFER
    assert "$3,000" in a.reply.body
    assert all(q.passed for q in a.quality_checks if q.check == "reply_claims_supported")


# --- disallowed types ------------------------------------------------------------

def test_scam_cannot_get_a_positive_reply():
    a = analyze(SCAM)
    assert a.classification.label == Category.SCAM
    with pytest.raises(ValueError):
        replies.generate(None, SCAM, a.deal, a.classification.label, ResponseType.INTERESTED)


# --- LLM rewrite validation ------------------------------------------------------

def llm_returning(subject, body):
    def completer(system, user):
        return json.dumps({"subject": subject, "body": body})
    return completer


GOOD = ("Hi Priya,\n\nThank you for the details on the Lumen Skincare campaign. The 2 Instagram "
        "Reels sound like a great fit, and I'd like to see the brief and contract before "
        "confirming.\n\nBest regards,\nSam")


def test_valid_llm_rewrite_is_used():
    d, _ = gen(LEGIT, ResponseType.INTERESTED, name="Sam", completer=llm_returning("Re: Collab", GOOD))
    assert d.source == "llm" and d.body == GOOD


@pytest.mark.parametrize("bad,reason", [
    (GOOD.replace("sound like", "for $5,000 sound like"), "amount"),
    (GOOD.replace("before confirming", "and we accept the deal"), "commits"),
    (GOOD + "\nBook a call: https://cal.example.net/sam", "contact details"),
    (GOOD.replace("Lumen Skincare campaign", "Lumen Skincare campaign starting April 2"), "date"),
])
def test_invalid_llm_rewrite_falls_back_to_template(bad, reason):
    d, _ = gen(LEGIT, ResponseType.INTERESTED, name="Sam", completer=llm_returning("Re", bad))
    assert d.source == "template"
    assert any("LLM draft rejected" in n and reason in n for n in d.notes), d.notes


def test_llm_must_keep_blanks():
    d, _ = gen(LEGIT, ResponseType.COUNTEROFFER,
               completer=llm_returning("Re", GOOD.replace("Sam", "Alex")))
    assert d.source == "template" and "[your rate]" in d.body
    assert any("removed required blanks" in n for n in d.notes)


def test_llm_outage_falls_back():
    def broken(system, user):
        raise ConnectionError
    d, _ = gen(LEGIT, ResponseType.INTERESTED, completer=broken)
    assert d.source == "template" and "LLM unavailable" in d.notes[0]


# --- drafts API --------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "drafts.db"))
    return TestClient(app)


def test_analyze_stores_first_draft(client):
    rec = client.post("/api/analyze", json={"body": LEGIT}).json()
    data = client.get(f"/api/analyses/{rec['id']}/drafts").json()
    assert len(data["drafts"]) == 1
    d = data["drafts"][0]
    assert d["version"] == 1 and d["source"] == "template" and d["status"] == "draft"
    assert "counteroffer" in data["allowed_types"] and data["tones"] == list(replies.TONES)


def test_regenerate_with_tone_and_type(client):
    rec = client.post("/api/analyze", json={"body": LEGIT}).json()
    r = client.post(f"/api/analyses/{rec['id']}/drafts",
                    json={"tone": "friendly", "response_type": "counteroffer"})
    assert r.status_code == 201
    d = r.json()
    assert d["version"] == 2 and d["tone"] == "friendly" and d["response_type"] == "counteroffer"
    assert "[your rate]" in d["placeholders"]


def test_regenerate_disallowed_type_rejected(client):
    rec = client.post("/api/analyze", json={"body": SCAM}).json()
    r = client.post(f"/api/analyses/{rec['id']}/drafts", json={"response_type": "interested"})
    assert r.status_code == 422


def test_regenerate_uses_configured_llm(client, monkeypatch):
    with_blank = GOOD.replace("\nSam", "\n[Your name]")  # no creator name saved in settings
    monkeypatch.setattr(llm, "get_completer", lambda: llm_returning("Re: Collab", with_blank))
    rec = client.post("/api/analyze", json={"body": LEGIT}).json()
    d = client.post(f"/api/analyses/{rec['id']}/drafts",
                    json={"response_type": "interested"}).json()
    assert d["source"] == "llm"
    no_llm = client.post(f"/api/analyses/{rec['id']}/drafts",
                         json={"response_type": "interested", "use_llm": False}).json()
    assert no_llm["source"] == "template"


def test_edit_revalidates_and_approve_flow(client):
    rec = client.post("/api/analyze", json={"body": LEGIT}).json()
    first = client.get(f"/api/analyses/{rec['id']}/drafts").json()["drafts"][0]

    blocked = client.post(f"/api/drafts/{first['id']}/approve")
    assert blocked.status_code == 422 and "[Your name]" in blocked.json()["detail"]

    edited = client.put(f"/api/drafts/{first['id']}", json={
        "subject": first["subject"],
        "body": first["body"].replace("[Your name]", "Sam") + "\nMy rate is $9,999."}).json()
    assert edited["source"] == "edited" and edited["placeholders"] == []
    claims = next(c for c in edited["checks"] if c["check"] == "reply_claims_supported")
    assert not claims["passed"]  # flagged for the human, who may still approve their own words

    second = client.post(f"/api/analyses/{rec['id']}/drafts", json={"use_llm": False}).json()
    ok = client.post(f"/api/drafts/{first['id']}/approve")
    assert ok.status_code == 200 and "Nothing was sent" in ok.json()["note"]
    assert ok.json()["analysis"]["status"] == "approved"
    statuses = {d["id"]: d["status"] for d in
                client.get(f"/api/analyses/{rec['id']}/drafts").json()["drafts"]}
    assert statuses[first["id"]] == "approved" and statuses[second["id"]] == "superseded"

    locked = client.put(f"/api/drafts/{first['id']}", json={"subject": "x", "body": "changed text"})
    assert locked.status_code == 409


def test_no_reply_cannot_be_approved(client):
    rec = client.post("/api/analyze", json={
        "body": "Grow your followers with our SEO services. Click here. Unsubscribe."}).json()
    d = client.get(f"/api/analyses/{rec['id']}/drafts").json()["drafts"][0]
    assert d["response_type"] == "no_reply"
    assert client.post(f"/api/drafts/{d['id']}/approve").status_code == 422


def test_missing_draft_404(client):
    assert client.post("/api/drafts/999/approve").status_code == 404
    assert client.put("/api/drafts/999", json={"subject": "a", "body": "b"}).status_code == 404
