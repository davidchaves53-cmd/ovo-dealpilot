"""Hardening: atomic decisions under concurrency, rollback, foreign keys, audit trail,
request limits, no leaks. All data is fictional."""
import sqlite3
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import db  # noqa: E402
from main import app  # noqa: E402

LEGIT = ("Hi Sam, Kiln Studio here. Budget: $3,000 for 1 YouTube integration. Go-live date: May 1. "
         "Usage rights: 60 days organic.\n\nBest,\nDana Lee")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEALPILOT_DB", str(tmp_path / "h.db"))
    return TestClient(app, raise_server_exceptions=False)


def ready_drafts(client, n=2):
    """An analysis with n open drafts whose blanks are filled."""
    rec = client.post("/api/analyze", json={"body": LEGIT, "sender": "dana@kilnstudio.example.com"}).json()
    for _ in range(n - 1):
        client.post(f"/api/analyses/{rec['id']}/drafts", json={"use_llm": False})
    ds = client.get(f"/api/analyses/{rec['id']}/drafts").json()["drafts"]
    for d in ds:
        client.put(f"/api/drafts/{d['id']}", json={"subject": d["subject"],
                                                   "body": d["body"].replace("[Your name]", "Sam")})
    return rec["id"], [d["id"] for d in ds]


def test_concurrent_approvals_produce_exactly_one_decision(client):
    analysis_id, draft_ids = ready_drafts(client, n=4)
    results = []

    def approve(did):
        results.append(TestClient(app, raise_server_exceptions=False)
                       .post(f"/api/drafts/{did}/approve").status_code)
    threads = [threading.Thread(target=approve, args=(d,)) for d in draft_ids]
    [t.start() for t in threads]
    [t.join() for t in threads]

    assert sorted(results) == [200, 409, 409, 409]
    ds = client.get(f"/api/analyses/{analysis_id}/drafts").json()["drafts"]
    approved = [d for d in ds if d["status"] == "approved"]
    assert len(approved) == 1
    rec = client.get(f"/api/analyses/{analysis_id}").json()
    assert rec["final_body"] == approved[0]["body"]
    hist = client.get(f"/api/analyses/{analysis_id}/history").json()
    assert [h["action"] for h in hist] == ["approve"] and hist[0]["draft_id"] == approved[0]["id"]


def test_concurrent_approve_and_reject_cannot_both_win(client):
    analysis_id, (draft_id,) = ready_drafts(client, n=1)
    results = {}

    def do(kind):
        c = TestClient(app, raise_server_exceptions=False)
        url = f"/api/drafts/{draft_id}/approve" if kind == "approve" else f"/api/analyses/{analysis_id}/reject"
        results[kind] = c.post(url).status_code
    threads = [threading.Thread(target=do, args=(k,)) for k in ("approve", "reject")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results.values()) == [200, 409]
    status = client.get(f"/api/analyses/{analysis_id}").json()["status"]
    assert status == ("approved" if results["approve"] == 200 else "rejected")
    assert len(client.get(f"/api/analyses/{analysis_id}/history").json()) == 1


def test_audit_trail_records_every_decision(client):
    analysis_id, (draft_id,) = ready_drafts(client, n=1)
    client.post(f"/api/drafts/{draft_id}/approve")
    client.post(f"/api/analyses/{analysis_id}/reopen")
    client.post(f"/api/analyses/{analysis_id}/reject")
    client.post(f"/api/analyses/{analysis_id}/reopen")
    hist = client.get(f"/api/analyses/{analysis_id}/history").json()
    assert [(h["action"], h["status_before"], h["status_after"]) for h in hist] == [
        ("approve", "pending_review", "approved"), ("reopen", "approved", "pending_review"),
        ("reject", "pending_review", "rejected"), ("reopen", "rejected", "pending_review")]
    assert all(h["created_at"] for h in hist)
    assert client.get("/api/analyses/999/history").status_code == 404


def test_edit_after_approval_is_refused_not_lost(client):
    analysis_id, (draft_id,) = ready_drafts(client, n=1)
    client.post(f"/api/drafts/{draft_id}/approve")
    before = client.get(f"/api/analyses/{analysis_id}").json()["final_body"]
    r = client.put(f"/api/drafts/{draft_id}", json={"subject": "x", "body": "late edit"})
    assert r.status_code == 409
    assert client.get(f"/api/analyses/{analysis_id}").json()["final_body"] == before


def test_create_is_atomic(client, monkeypatch):
    real = db.insert_analysis_with_draft

    def failing(*args, **kwargs):
        draft = dict(args[5])
        draft["response_type"] = None  # violates NOT NULL on the draft insert
        return real(*args[:5], draft)
    monkeypatch.setattr(db, "insert_analysis_with_draft", failing)
    r = client.post("/api/analyze", json={"body": LEGIT})
    assert r.status_code == 500 and "Internal error" in r.json()["detail"]
    monkeypatch.setattr(db, "insert_analysis_with_draft", real)
    assert client.get("/api/analyses").json() == []  # analysis rolled back with its draft


def test_foreign_keys_enforced(client, tmp_path):
    client.get("/api/analyses")  # initialise schema
    with db.connect() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO drafts (analysis_id, version, response_type, tone, subject, "
                         "body, source, created_at, updated_at) VALUES (999, 1, 'x', 'professional', "
                         "'s', 'b', 'template', 't', 't')")


def test_existing_database_is_upgraded_without_data_loss(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE analyses (id INTEGER PRIMARY KEY AUTOINCREMENT, email_id TEXT NOT NULL, "
                "created_at TEXT NOT NULL, sender TEXT, subject TEXT, body TEXT NOT NULL, "
                "analysis_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending_review', "
                "final_subject TEXT, final_body TEXT, reviewed_at TEXT)")
    old.execute("INSERT INTO analyses (email_id, created_at, body, analysis_json) VALUES ('old', 't', 'b', '{}')")
    old.commit(); old.close()
    monkeypatch.setenv("DEALPILOT_DB", str(path))
    db._initialised.discard(str(path))
    with db.connect() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert conn.execute("SELECT email_id FROM analyses").fetchone()[0] == "old"
    assert "body_hash" in cols and {"drafts", "decisions"} <= tables


def test_oversized_request_rejected(client):
    r = client.post("/api/analyze", content=b"{" + b" " * 1_100_000 + b"}",
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and "too large" in r.json()["detail"]


def test_errors_never_leak_environment_or_traces(client, monkeypatch):
    import main
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-secret-value-not-real")

    def boom(*a, **k):
        raise RuntimeError("Traceback with test-secret-value-not-real inside")
    monkeypatch.setattr(main, "analyze", boom)
    r = client.post("/api/analyze", json={"body": LEGIT})
    assert r.status_code == 500
    assert "test-secret-value-not-real" not in r.text and "Traceback" not in r.text


# --- .env loading and stable default paths (Windows deployment fixes) --------------------

def test_env_file_parsing_and_precedence(tmp_path, monkeypatch):
    import envfile
    f = tmp_path / ".env"
    f.write_text('\ufeff# comment\nDP_A=one\nexport DP_B="two words"\nDP_C=three   # inline comment\n'
                 "DP_D='four'\nnot a line\nDP_E=\n", encoding="utf-8")
    monkeypatch.setenv("DP_A", "from-terminal")
    for k in ("DP_B", "DP_C", "DP_D", "DP_E"):
        monkeypatch.delenv(k, raising=False)
    loaded = envfile.load([f])
    import os
    assert os.environ["DP_A"] == "from-terminal"  # terminal wins
    assert os.environ["DP_B"] == "two words" and os.environ["DP_C"] == "three"
    assert os.environ["DP_D"] == "four" and os.environ["DP_E"] == ""
    assert "DP_A" not in loaded and set(loaded) == {"DP_B", "DP_C", "DP_D", "DP_E"}


def test_missing_env_file_is_fine(tmp_path):
    import envfile
    assert envfile.load([tmp_path / "nope.env"]) == []


def test_default_db_and_settings_paths_do_not_depend_on_cwd(monkeypatch, tmp_path):
    import scoring
    monkeypatch.delenv("DEALPILOT_DB", raising=False)
    monkeypatch.delenv("DEALPILOT_SETTINGS", raising=False)
    monkeypatch.chdir(tmp_path)
    backend = Path(__file__).resolve().parents[1]
    assert Path(db.db_path()) == backend / "dealpilot.db"
    assert scoring.settings_path() == backend / "settings.json"


# --- Audit corrections F-03 (settings merge) and F-04 (no input echo) -------------------

def test_partial_settings_update_keeps_other_values(client):
    client.put("/api/settings", json={"creator": {"min_rate": 2500}, "reply": {"tone": "friendly"}})
    r = client.put("/api/settings", json={})
    assert r.status_code == 200
    s = client.get("/api/settings").json()
    assert s["creator"]["min_rate"] == 2500 and s["reply"]["tone"] == "friendly"
    client.put("/api/settings", json={"creator": {"currency": "EUR"}})
    s = client.get("/api/settings").json()
    assert s["creator"]["min_rate"] == 2500 and s["creator"]["currency"] == "EUR"


def test_invalid_settings_rejected_without_saving(client):
    client.put("/api/settings", json={"creator": {"min_rate": 1000}})
    r = client.put("/api/settings", json={"weights": {"compensation": -5}})
    assert r.status_code == 422 and "input" not in str(r.json())
    assert client.get("/api/settings").json()["creator"]["min_rate"] == 1000


def test_validation_errors_do_not_echo_input(client):
    secret_text = "PRIVATE-EMAIL-TEXT " * 40
    r = client.post("/api/analyze", json={"subject": secret_text, "body": "hi"})
    assert r.status_code == 422
    assert "PRIVATE-EMAIL-TEXT" not in r.text
    assert r.json()["detail"][0]["loc"][-1] == "subject"
