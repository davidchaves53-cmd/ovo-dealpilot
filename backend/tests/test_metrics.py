"""Overview metrics and synthetic seed data."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import app  # noqa: E402
from seed_data import SYNTHETIC_EMAILS  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "m.db"))
    return TestClient(app)


def test_empty_metrics_are_zero_not_fake(client):
    m = client.get("/api/metrics").json()
    assert m["total_processed"] == 0 and m["legitimate"] == 0
    assert m["potential_value"]["by_currency"] == {}
    assert m["avg_processing_ms"] == 0.0


def test_seed_is_synthetic_and_idempotent(client):
    assert all(e["sender"].endswith(".example.com") for e in SYNTHETIC_EMAILS)
    first = client.post("/api/demo/seed").json()
    again = client.post("/api/demo/seed").json()
    assert first["added"] == len(SYNTHETIC_EMAILS) and again["added"] == 0
    assert len(client.get("/api/analyses").json()) == len(SYNTHETIC_EMAILS)
    one = client.get("/api/analyses").json()[0]
    assert len(client.get(f"/api/analyses/{one['id']}/drafts").json()["drafts"]) == 1


def test_metrics_match_records(client):
    client.post("/api/demo/seed")
    rows = client.get("/api/analyses").json()
    m = client.get("/api/metrics").json()
    triage = [r["analysis"]["triage"] for r in rows]
    assert m["total_processed"] == len(rows)
    assert m["legitimate"] == triage.count("legitimate_opportunity")
    assert m["suspicious"] == triage.count("suspicious_possible_scam")
    assert m["spam"] == triage.count("spam")
    assert sum(m["priority_counts"].values()) == len(rows)
    expected = sum(r["analysis"]["deal"]["budget_amount"] or 0 for r in rows
                   if r["analysis"]["triage"] in ("legitimate_opportunity", "uncertain_needs_review"))
    assert m["potential_value"]["by_currency"].get("USD", 0) == expected
    assert m["legitimate"] >= 3 and m["suspicious"] >= 2 and m["spam"] >= 1


def test_value_excludes_rejected_and_scams(client):
    client.post("/api/demo/seed")
    before = client.get("/api/metrics").json()["potential_value"]["by_currency"]["USD"]
    rows = client.get("/api/analyses").json()
    top = max((r for r in rows if r["analysis"]["triage"] == "legitimate_opportunity"),
              key=lambda r: r["analysis"]["deal"]["budget_amount"] or 0)
    client.post(f"/api/analyses/{top['id']}/reject")
    after = client.get("/api/metrics").json()
    assert after["potential_value"]["by_currency"]["USD"] == before - top["analysis"]["deal"]["budget_amount"]
    assert after["status_counts"]["rejected"] == 1


def test_approval_reduces_awaiting(client):
    client.post("/api/demo/seed")
    before = client.get("/api/metrics").json()["drafts_awaiting_approval"]
    rec = next(r for r in client.get("/api/analyses").json()
               if r["analysis"]["triage"] == "legitimate_opportunity")
    client.post(f"/api/analyses/{rec['id']}/approve", json={"subject": "Re", "body": "Thanks, Sam"})
    assert client.get("/api/metrics").json()["drafts_awaiting_approval"] == before - 1
