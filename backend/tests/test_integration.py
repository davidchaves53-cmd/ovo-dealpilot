"""End-to-end integration through the real API, database and analysis engine.

Covers the 9-step workflow (load, classify, extract, evaluate, screen, draft, display data,
human review/edit, save decision) and checks that every record stays consistent across
analyses, drafts, metrics and the arena export. All data is fictional (seed_data.py).
"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import app  # noqa: E402
from seed_data import SYNTHETIC_EMAILS  # noqa: E402

BY_ID = {e["email_id"]: e for e in SYNTHETIC_EMAILS}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "integration.db"))
    return TestClient(app, raise_server_exceptions=False)


def drafts(client, analysis_id):
    return client.get(f"/api/analyses/{analysis_id}/drafts").json()["drafts"]


def assert_consistent(client):
    """Invariants that must hold after any sequence of actions."""
    rows = client.get("/api/analyses").json()
    m = client.get("/api/metrics").json()
    arena = {r["email_id"]: r for r in client.get("/api/arena/export").json()["records"]}
    assert m["total_processed"] == len(rows) == len(arena)
    assert sum(m["status_counts"].values()) == len(rows)
    for r in rows:
        ds = drafts(client, r["id"])
        approved = [d for d in ds if d["status"] == "approved"]
        assert ds, f"analysis {r['id']} has no draft"
        assert [d["version"] for d in ds] == sorted((d["version"] for d in ds), reverse=True)
        if r["status"] == "approved":
            assert len(approved) == 1
            assert (r["final_subject"], r["final_body"]) == (approved[0]["subject"], approved[0]["body"])
            assert arena[r["email_id"]]["reply"]["body"] == r["final_body"]
            assert arena[r["email_id"]]["reply"]["source"] == "human_approved"
        else:
            assert not approved, f"{r['status']} analysis {r['id']} has an approved draft"
        if r["status"] == "rejected":
            assert all(d["status"] == "superseded" for d in ds)
        assert arena[r["email_id"]]["review_status"] == r["status"]


# --- the full workflow, one email ---------------------------------------------

def test_full_workflow_single_email(client):
    e = BY_ID["syn_003"]  # TrailForge: legitimate, P1

    # 1-6: load -> classify -> extract -> evaluate -> screen -> draft
    rec = client.post("/api/analyze", json=e)
    assert rec.status_code == 201
    rec = rec.json()
    a = rec["analysis"]
    assert rec["status"] == "pending_review" and rec["body"] == e["body"]
    assert a["triage"] == "legitimate_opportunity"
    assert a["classification"]["label"] == "high_value_opportunity" and a["classification"]["evidence"]
    assert a["deal"]["brand_name"] == "TrailForge" and a["deal"]["budget_amount"] == 7500
    assert a["opportunity"]["priority"] == "P1" and a["opportunity"]["factors"]
    assert a["risk"]["level"] == "low" and a["risk"]["statement"]
    assert [t["stage"] for t in a["timings"]][:5] == [
        "extraction", "llm_assist", "scam_risk", "intent", "classification"]
    ds = drafts(client, rec["id"])
    assert len(ds) == 1 and ds[0]["response_type"] == a["reply"]["response_type"] == "interested"

    # 7: the data the dashboard displays comes from these endpoints
    assert client.get(f"/api/analyses/{rec['id']}").json()["analysis"] == a
    m = client.get("/api/metrics").json()
    assert m["total_processed"] == 1 and m["legitimate"] == 1 and m["drafts_awaiting_approval"] == 1
    assert m["potential_value"]["by_currency"] == {"USD": 7500.0}

    # 8: human review: regenerate in another tone, then edit
    v2 = client.post(f"/api/analyses/{rec['id']}/drafts", json={"tone": "friendly", "use_llm": False}).json()
    assert v2["version"] == 2 and v2["tone"] == "friendly"
    blocked = client.post(f"/api/drafts/{v2['id']}/approve")
    assert blocked.status_code == 422 and "[Your name]" in blocked.json()["detail"]
    final_body = v2["body"].replace("[Your name]", "Sam Rivera")
    edited = client.put(f"/api/drafts/{v2['id']}", json={"subject": v2["subject"], "body": final_body}).json()
    assert edited["source"] == "edited" and edited["placeholders"] == []

    # 9: save the final decision and draft
    ok = client.post(f"/api/drafts/{v2['id']}/approve")
    assert ok.status_code == 200 and "Nothing was sent" in ok.json()["note"]
    saved = client.get(f"/api/analyses/{rec['id']}").json()
    assert saved["status"] == "approved" and saved["final_body"] == final_body and saved["reviewed_at"]
    assert {d["version"]: d["status"] for d in drafts(client, rec["id"])} == {1: "superseded", 2: "approved"}
    m = client.get("/api/metrics").json()
    assert m["drafts_awaiting_approval"] == 0 and m["status_counts"]["approved"] == 1
    assert_consistent(client)


# --- every synthetic email through the pipeline --------------------------------

def test_every_synthetic_email_end_to_end(client):
    assert client.post("/api/demo/seed").json()["added"] == len(SYNTHETIC_EMAILS)
    rows = {r["email_id"]: r for r in client.get("/api/analyses").json()}
    expected = {
        "syn_001": "legitimate_opportunity", "syn_002": "legitimate_opportunity",
        "syn_003": "legitimate_opportunity", "syn_004": "uncertain_needs_review",
        "syn_005": "uncertain_needs_review", "syn_008": "suspicious_possible_scam",
        "syn_009": "suspicious_possible_scam", "syn_010": "suspicious_possible_scam",
        "syn_011": "spam", "syn_012": "uncertain_needs_review",
    }
    for email_id, triage in expected.items():
        assert rows[email_id]["analysis"]["triage"] == triage, email_id
    for r in rows.values():
        a = r["analysis"]
        # quality control ran and generated replies never invent facts
        checks = {q["check"]: q for q in a["quality_checks"]}
        assert checks["reply_claims_supported"]["passed"], r["email_id"]
        assert checks["reply_appropriate"]["passed"], r["email_id"]
        # suspicious emails never get a positive reply
        if a["triage"] == "suspicious_possible_scam" and a["classification"]["label"] == "scam":
            assert a["reply"]["response_type"] == "verify_before_proceeding"
    assert_consistent(client)


# --- decisions and state transitions -------------------------------------------

def _approve_first_draft(client, analysis_id):
    d = drafts(client, analysis_id)[0]
    client.put(f"/api/drafts/{d['id']}", json={"subject": d["subject"],
                                               "body": d["body"].replace("[Your name]", "Sam")})
    return client.post(f"/api/drafts/{d['id']}/approve")


def test_reject_then_reopen_then_approve(client):
    rec = client.post("/api/analyze", json=BY_ID["syn_001"]).json()
    d = drafts(client, rec["id"])[0]

    assert client.post(f"/api/analyses/{rec['id']}/reject").json()["status"] == "rejected"
    assert all(x["status"] == "superseded" for x in drafts(client, rec["id"]))
    assert client.post(f"/api/drafts/{d['id']}/approve").status_code == 409
    assert client.post(f"/api/analyses/{rec['id']}/drafts", json={}).status_code == 409
    assert client.post(f"/api/analyses/{rec['id']}/reject").status_code == 409
    assert_consistent(client)

    assert client.post(f"/api/analyses/{rec['id']}/reopen").json()["status"] == "pending_review"
    assert drafts(client, rec["id"])[0]["status"] == "draft"  # newest draft reopened
    assert _approve_first_draft(client, rec["id"]).status_code == 200
    assert client.post(f"/api/analyses/{rec['id']}/reject").status_code == 409
    assert_consistent(client)

    assert client.post(f"/api/analyses/{rec['id']}/reopen").status_code == 200
    assert client.post(f"/api/analyses/{rec['id']}/reopen").status_code == 409
    assert client.get(f"/api/analyses/{rec['id']}").json()["final_body"] is None
    assert_consistent(client)


def test_superseded_draft_cannot_be_approved(client):
    rec = client.post("/api/analyze", json=BY_ID["syn_002"]).json()
    v1 = drafts(client, rec["id"])[0]
    client.post(f"/api/analyses/{rec['id']}/drafts", json={"use_llm": False})
    assert _approve_first_draft(client, rec["id"]).status_code == 200  # approves v2
    assert client.post(f"/api/drafts/{v1['id']}/approve").status_code == 409
    assert_consistent(client)


def test_spam_cannot_be_approved_through_either_endpoint(client):
    rec = client.post("/api/analyze", json=BY_ID["syn_011"]).json()
    d = drafts(client, rec["id"])[0]
    assert d["response_type"] == "no_reply"
    assert client.post(f"/api/drafts/{d['id']}/approve").status_code == 422
    assert client.post(f"/api/analyses/{rec['id']}/approve",
                       json={"subject": "Re", "body": "Hello friend"}).status_code == 422
    assert client.post(f"/api/analyses/{rec['id']}/reject").status_code == 200
    assert_consistent(client)


# --- settings change re-scores without touching decisions ----------------------

def test_settings_rescore_keeps_decisions_and_drafts(client):
    client.post("/api/demo/seed")
    rows = client.get("/api/analyses").json()
    approved_id = next(r["id"] for r in rows if r["email_id"] == "syn_001")
    rejected_id = next(r["id"] for r in rows if r["email_id"] == "syn_010")
    _approve_first_draft(client, approved_id)
    client.post(f"/api/analyses/{rejected_id}/reject")
    before = {r["id"]: (r["status"], r["final_body"]) for r in client.get("/api/analyses").json()}
    drafts_before = {i: drafts(client, i) for i in before}

    cfg = client.get("/api/settings").json()
    cfg["creator"].update(platforms=["YouTube"], min_rate=5000, display_name="Sam")
    assert client.put("/api/settings", json=cfg).json()["rescored"] == len(rows)

    after = {r["id"]: (r["status"], r["final_body"]) for r in client.get("/api/analyses").json()}
    assert after == before
    assert {i: drafts(client, i) for i in before} == drafts_before
    rescored = client.get(f"/api/analyses/{approved_id}").json()["analysis"]["opportunity"]
    assert next(f for f in rescored["factors"] if f["name"] == "creator_fit")["status"] == "scored"
    assert_consistent(client)


# --- error handling -------------------------------------------------------------

def test_clear_errors(client):
    assert client.post("/api/analyze", json={"body": "  "}).status_code == 422
    assert client.post("/api/analyze", json={"body": "x" * 60_000}).status_code == 422
    assert client.get("/api/analyses/999").status_code == 404
    assert client.get("/api/analyses/abc").status_code == 422
    assert client.post("/api/drafts/999/approve").status_code == 404
    bad = client.put("/api/settings", json={"weights": {}, "creator": {},
                                            "risk": {"review_at": 60, "suspicious_at": 50, "high_at": 75}})
    assert bad.status_code == 422


def test_unexpected_errors_return_json_without_leaking_content(client, monkeypatch):
    import main
    secret = "PRIVATE-EMAIL-BODY-123"

    def boom(*args, **kwargs):
        raise RuntimeError(secret)
    monkeypatch.setattr(main, "analyze", boom)
    r = client.post("/api/analyze", json={"body": "Hello from Kiln Studio, campaign inquiry."})
    assert r.status_code == 500
    assert "Internal error" in r.json()["detail"] and secret not in r.text


def test_arena_cli_writes_internal_export_only(client, tmp_path):
    import json
    import export_arena
    client.post("/api/demo/seed")
    code = export_arena.main(["--out-dir", str(tmp_path)])
    assert code == 0
    data = json.loads((tmp_path / "internal_export.json").read_text(encoding="utf-8"))
    assert len(data) == len(SYNTHETIC_EMAILS)
    assert {"email_id", "triage", "classification", "review_status", "reply"} <= set(data[0])
    assert not (tmp_path / "answers.json").exists()  # official format unknown: not written
