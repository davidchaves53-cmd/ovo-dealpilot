"""SQLite storage for analyses and the human approval workflow (stdlib sqlite3, no ORM).

Status flow: pending_review -> approved | rejected. Approving stores the final reply text;
nothing is ever sent from this app.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id      TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    body_hash     TEXT,
    sender        TEXT,
    subject       TEXT,
    body          TEXT NOT NULL,
    analysis_json TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending_review'
                  CHECK (status IN ('pending_review', 'approved', 'rejected')),
    final_subject TEXT,
    final_body    TEXT,
    reviewed_at   TEXT
);

CREATE TABLE IF NOT EXISTS drafts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id   INTEGER NOT NULL REFERENCES analyses(id),
    version       INTEGER NOT NULL,
    response_type TEXT NOT NULL,
    tone          TEXT NOT NULL,
    subject       TEXT NOT NULL,
    body          TEXT NOT NULL,
    source        TEXT NOT NULL CHECK (source IN ('template', 'llm', 'edited')),
    checks_json   TEXT NOT NULL DEFAULT '[]',
    notes_json    TEXT NOT NULL DEFAULT '[]',
    status        TEXT NOT NULL DEFAULT 'draft'
                  CHECK (status IN ('draft', 'approved', 'superseded')),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_drafts_analysis ON drafts(analysis_id);

CREATE TABLE IF NOT EXISTS decisions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id   INTEGER NOT NULL REFERENCES analyses(id),
    action        TEXT NOT NULL CHECK (action IN ('approve', 'reject', 'reopen')),
    draft_id      INTEGER REFERENCES drafts(id),
    status_before TEXT NOT NULL,
    status_after  TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_decisions_analysis ON decisions(analysis_id);
CREATE INDEX IF NOT EXISTS idx_analyses_hash ON analyses(body_hash);
"""

_initialised: set[str] = set()


def db_path() -> str:
    # Default lives next to this file, so the database is the same wherever the server is started.
    return os.environ.get("DEALPILOT_DB", str(Path(__file__).resolve().parent / "dealpilot.db"))


def _init(conn: sqlite3.Connection, path: str) -> None:
    """Create/upgrade tables once per database file per process (additive only)."""
    if path in _initialised:
        return
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
    if cols and "body_hash" not in cols:  # upgrade a database created by an earlier version
        conn.execute("ALTER TABLE analyses ADD COLUMN body_hash TEXT")
    conn.executescript(SCHEMA)
    _initialised.add(path)


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """One connection = one transaction: committed on success, rolled back on any error."""
    path = db_path()
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        _init(conn, path)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def body_hash(body: str) -> str:
    """Hash of the whitespace-normalised, lower-cased body, for duplicate detection."""
    return hashlib.sha256(" ".join(body.lower().split()).encode("utf-8")).hexdigest()


def find_duplicate(body: str) -> Optional[int]:
    with connect() as conn:
        row = conn.execute("SELECT id FROM analyses WHERE body_hash = ? ORDER BY id LIMIT 1",
                           (body_hash(body),)).fetchone()
    return int(row["id"]) if row else None




def insert_analysis_with_draft(email_id: str, sender: Optional[str], subject: Optional[str],
                               body: str, analysis: dict, draft: dict) -> int:
    """Store an analysis and its first draft in ONE transaction (no analysis without a draft)."""
    with connect() as conn:
        now = _now()
        cur = conn.execute(
            "INSERT INTO analyses (email_id, created_at, body_hash, sender, subject, body, "
            "analysis_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (email_id, now, body_hash(body), sender, subject, body, json.dumps(analysis)))
        analysis_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO drafts (analysis_id, version, response_type, tone, subject, body, source, "
            "checks_json, notes_json, created_at, updated_at) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (analysis_id, draft["response_type"], draft["tone"], draft["subject"], draft["body"],
             draft["source"], json.dumps(draft["checks"]), json.dumps(draft.get("notes", [])), now, now))
        return analysis_id


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["analysis"] = json.loads(d.pop("analysis_json"))
    return d


def get_analysis(analysis_id: int) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_analyses() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM analyses ORDER BY id DESC").fetchall()
    return [_row_to_dict(r) for r in rows]


def update_analysis(analysis_id: int, analysis: dict) -> None:
    with connect() as conn:
        conn.execute("UPDATE analyses SET analysis_json = ? WHERE id = ?",
                     (json.dumps(analysis), analysis_id))


def _draft_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["checks"] = json.loads(d.pop("checks_json"))
    d["notes"] = json.loads(d.pop("notes_json"))
    return d


def insert_draft(analysis_id: int, response_type: str, tone: str, subject: str, body: str,
                 source: str, checks: list[dict], notes: list[str]) -> int:
    with connect() as conn:
        version = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM drafts "
                               "WHERE analysis_id = ?", (analysis_id,)).fetchone()[0]
        now = _now()
        cur = conn.execute(
            "INSERT INTO drafts (analysis_id, version, response_type, tone, subject, body, "
            "source, checks_json, notes_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (analysis_id, version, response_type, tone, subject, body, source,
             json.dumps(checks), json.dumps(notes), now, now))
        return int(cur.lastrowid)


def get_draft(draft_id: int) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
    return _draft_row(row) if row else None


def list_drafts(analysis_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM drafts WHERE analysis_id = ? ORDER BY version DESC",
                            (analysis_id,)).fetchall()
    return [_draft_row(r) for r in rows]


def update_draft(draft_id: int, subject: str, body: str, checks: list[dict]) -> bool:
    """Only open drafts can change; returns False if it was approved/superseded meanwhile."""
    with connect() as conn:
        cur = conn.execute("UPDATE drafts SET subject = ?, body = ?, source = 'edited', "
                           "checks_json = ?, updated_at = ? WHERE id = ? AND status = 'draft'",
                           (subject, body, json.dumps(checks), _now(), draft_id))
        return cur.rowcount == 1










# ---------------------------------------------------------------------------
# Atomic decisions: state change + draft statuses + audit row in ONE transaction.
# Each returns False if the state changed underneath (e.g. a concurrent click).
# ---------------------------------------------------------------------------

def _log(conn: sqlite3.Connection, analysis_id: int, action: str, before: str, after: str,
         draft_id: Optional[int] = None) -> None:
    conn.execute("INSERT INTO decisions (analysis_id, action, draft_id, status_before, "
                 "status_after, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                 (analysis_id, action, draft_id, before, after, _now()))


def decide_approve(analysis_id: int, draft_id: int) -> bool:
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        d = conn.execute("SELECT subject, body FROM drafts WHERE id = ? AND analysis_id = ? "
                         "AND status = 'draft'", (draft_id, analysis_id)).fetchone()
        if d is None:
            conn.rollback()
            return False
        now = _now()
        cur = conn.execute("UPDATE analyses SET status = 'approved', final_subject = ?, final_body = ?, "
                           "reviewed_at = ? WHERE id = ? AND status = 'pending_review'",
                           (d["subject"], d["body"], now, analysis_id))
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.execute("UPDATE drafts SET status = 'superseded', updated_at = ? WHERE analysis_id = ? "
                     "AND id != ? AND status = 'draft'", (now, analysis_id, draft_id))
        conn.execute("UPDATE drafts SET status = 'approved', updated_at = ? WHERE id = ?", (now, draft_id))
        _log(conn, analysis_id, "approve", "pending_review", "approved", draft_id)
        return True


def decide_reject(analysis_id: int) -> bool:
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        now = _now()
        cur = conn.execute("UPDATE analyses SET status = 'rejected', final_subject = NULL, "
                           "final_body = NULL, reviewed_at = ? WHERE id = ? AND status = 'pending_review'",
                           (now, analysis_id))
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.execute("UPDATE drafts SET status = 'superseded', updated_at = ? WHERE analysis_id = ? "
                     "AND status = 'draft'", (now, analysis_id))
        _log(conn, analysis_id, "reject", "pending_review", "rejected")
        return True


def decide_reopen(analysis_id: int) -> bool:
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT status FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        if row is None or row["status"] == "pending_review":
            conn.rollback()
            return False
        before, now = row["status"], _now()
        conn.execute("UPDATE analyses SET status = 'pending_review', final_subject = NULL, "
                     "final_body = NULL, reviewed_at = ? WHERE id = ?", (now, analysis_id))
        cur = conn.execute("UPDATE drafts SET status = 'draft', updated_at = ? WHERE analysis_id = ? "
                           "AND status = 'approved'", (now, analysis_id))
        if cur.rowcount == 0:  # was rejected: reopen the newest draft
            conn.execute("UPDATE drafts SET status = 'draft', updated_at = ? WHERE id = (SELECT id FROM "
                         "drafts WHERE analysis_id = ? ORDER BY version DESC LIMIT 1)", (now, analysis_id))
        _log(conn, analysis_id, "reopen", before, "pending_review")
        return True


def list_decisions(analysis_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM decisions WHERE analysis_id = ? ORDER BY id",
                            (analysis_id,)).fetchall()
    return [dict(r) for r in rows]
