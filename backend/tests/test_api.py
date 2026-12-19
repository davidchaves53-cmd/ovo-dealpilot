"""API tests. Each test gets its own temporary SQLite file. All emails are fictional."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import app  # noqa: E402

SCAM = ("Dear creator,\nYou were selected for a $12,000 ambassador deal. Pay the $150 onboarding "
        "fee in Bitcoin within 24 hours. Message us on WhatsApp.")
LEGIT = ("Hi Sam,\nI'm Priya from Lumen Skincare. Product launch campaign.\n"
         "Deliverables: 2 Instagram Reels\nBudget: $4,500\nGo-live date: March 15\n"
         "Usage rights: 30 days paid usage.\n\nBest,\nPriya Shah")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "test.db"))
    return TestClient(app)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_analyze_scam_is_stored_pending(client):
    r = client.post("/api/analyze", json={"body": SCAM, "sender": "vip@quickfame.example.com"})
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "pending_review"
    assert data["analysis"]["classification"]["label"] == "scam"
    assert data["analysis"]["risk"]["score"] >= 50


def test_empty_body_rejected(client):
    assert client.post("/api/analyze", json={"body": "   "}).status_code == 422
    assert client.post("/api/analyze", json={}).status_code == 422


def test_approve_saves_edited_reply_and_sends_nothing(client):
    created = client.post("/api/analyze", json={"body": LEGIT}).json()
    r = client.post(f"/api/analyses/{created['id']}/approve",
                    json={"subject": "Re: Lumen", "body": "Edited reply"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "approved"
    assert data["final_body"] == "Edited reply"
    assert "Nothing was sent" in data["note"]


def test_reject_and_queue(client):
    a = client.post("/api/analyze", json={"body": LEGIT}).json()
    client.post("/api/analyze", json={"body": SCAM})
    assert client.post(f"/api/analyses/{a['id']}/reject").json()["status"] == "rejected"
    queue = client.get("/api/analyses").json()
    assert len(queue) == 2
    assert queue[0]["id"] > queue[1]["id"]


def test_missing_analysis_404(client):
    assert client.get("/api/analyses/999").status_code == 404
    assert client.post("/api/analyses/999/reject").status_code == 404


def test_arena_export_reports_blocked_official_format(client):
    client.post("/api/analyze", json={"body": SCAM, "email_id": "b"})
    client.post("/api/analyze", json={"body": LEGIT, "email_id": "a"})
    data = client.get("/api/arena/export").json()
    assert data["official_format"] is False and data["status"].startswith("blocked")
    assert [rec["email_id"] for rec in data["records"]] == ["b", "a"]  # processing order
    assert data["validation"]["ok"] and data["validation"]["parse_ok"]
