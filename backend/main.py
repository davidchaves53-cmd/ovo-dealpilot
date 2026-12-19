"""OVO DealPilot API. Run from the backend folder:  uvicorn main:app --reload

Endpoints
  GET  /api/health
  POST /api/analyze                      analyze one email, store it as pending_review
  GET  /api/analyses                     review queue (newest first)
  GET  /api/analyses/{id}
  POST /api/analyses/{id}/approve        human approves (optionally edited) reply; NOT sent
  POST /api/analyses/{id}/reject         reject (pending only); open drafts are superseded
  POST /api/analyses/{id}/reopen         undo an approve/reject decision
  GET  /api/analyses/{id}/history        audit trail of approve/reject/reopen decisions
  GET  /api/arena/export                 internal export records + validation + official-kit status
  GET  /api/arena/status                 which official kit files are present (mapping blocked if none)
  GET  /api/analyses/{id}/drafts         all reply drafts (newest first) + allowed types and tones
  POST /api/analyses/{id}/drafts         regenerate a draft (type, tone, optional LLM)
  PUT  /api/drafts/{id}                  save a user edit (re-validated)
  POST /api/drafts/{id}/approve          approve a draft; blocked while [blanks] remain. NOT sent.
  GET  /api/metrics                      overview numbers, computed from stored records only
  POST /api/demo/seed                    load the fictional synthetic emails (skips duplicates)
  GET  /api/settings                     scoring weights + creator profile
  PUT  /api/settings                     save them and re-score every stored email
"""
from __future__ import annotations

import os
import uuid
from typing import Optional

import logging

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import envfile

envfile.load()  # optional .env (never overrides variables set in the terminal)

import arena  # noqa: E402
import db  # noqa: E402
import llm
import replies
import scoring
from core import EmailInputError, analyze, to_arena_record
from schemas import Analysis, QualityCheck, ResponseType

app = FastAPI(title="OVO DealPilot", version="0.1.0")

log = logging.getLogger("dealpilot")
MAX_REQUEST_BYTES = 1_000_000


@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_REQUEST_BYTES:
        return JSONResponse(status_code=413, content={"detail": "Request too large (limit 1 MB)."})
    return await call_next(request)


def _safe_errors(errors) -> list[dict]:
    # Keep type, location and message; drop "input" so submitted email text is never echoed back.
    return [{k: e[k] for k in ("type", "loc", "msg") if k in e} for e in errors]


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": _safe_errors(exc.errors())})


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the error type and route only: never email bodies, drafts or settings.
    log.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal error. Nothing was changed "
                                                            "if the request did not complete."})


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("DEALPILOT_CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


class AnalyzeRequest(BaseModel):
    sender: Optional[str] = Field(default=None, max_length=320)
    subject: Optional[str] = Field(default=None, max_length=500)
    body: str = Field(max_length=50_000)
    email_id: Optional[str] = Field(default=None, max_length=100)


class RegenerateRequest(BaseModel):
    response_type: Optional[ResponseType] = None
    tone: Optional[str] = Field(default=None, pattern="^(professional|friendly|concise)$")
    use_llm: bool = True


class ApproveRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=20_000)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "ovo-dealpilot", "version": app.version}


@app.post("/api/analyze", status_code=201)
def analyze_email(req: AnalyzeRequest) -> dict:
    return _create_analysis(req)


def _create_analysis(req: AnalyzeRequest) -> dict:
    email_id = req.email_id or f"email_{uuid.uuid4().hex[:8]}"
    try:
        result = analyze(req.body, sender=req.sender, subject=req.subject, email_id=email_id)
    except EmailInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    duplicate_of = db.find_duplicate(req.body)
    if duplicate_of is not None:
        result.quality_checks.append(QualityCheck(
            check="duplicate_email", passed=False,
            detail=f"Same email already analysed as #{duplicate_of}"))
        result.needs_human_review = True
        result.review_reasons.append(f"Duplicate of analysis #{duplicate_of}")
    analysis_id = db.insert_analysis_with_draft(email_id, req.sender, req.subject, req.body,
                                                result.model_dump(mode="json"),
                                                _initial_draft(req.body, result))
    return {**db.get_analysis(analysis_id), "duplicate_of": duplicate_of}


def _allowed_amounts(config: scoring.ScoringConfig) -> list[str]:
    c = config.creator
    return [replies._money(c.min_rate, c.currency)] if c.min_rate is not None else []


def _initial_draft(body: str, result: Analysis) -> dict:
    config = scoring.load_config()
    checks = replies.validate_draft(result.reply.body, body, result.classification.label,
                                    result.reply.response_type, _allowed_amounts(config))
    return {"response_type": result.reply.response_type.value, "tone": config.reply.tone,
            "subject": result.reply.subject, "body": result.reply.body, "source": "template",
            "checks": [c.model_dump() for c in checks], "notes": []}


def _with_placeholders(draft: dict) -> dict:
    return {**draft, "placeholders": replies.placeholders_in(draft["body"])}


@app.get("/api/analyses")
def list_analyses() -> list[dict]:
    return db.list_analyses()


def _get_or_404(analysis_id: int) -> dict:
    row = db.get_analysis(analysis_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return row


@app.get("/api/analyses/{analysis_id}")
def get_analysis(analysis_id: int) -> dict:
    return _get_or_404(analysis_id)


@app.post("/api/analyses/{analysis_id}/approve")
def approve(analysis_id: int, req: ApproveRequest) -> dict:
    """Approve text typed directly (kept for simple clients). Stored as an edited draft."""
    row = _get_or_404(analysis_id)
    _require_pending(row)
    a = Analysis.model_validate(row["analysis"])
    if a.reply.response_type == ResponseType.NO_REPLY:
        raise HTTPException(status_code=422, detail="This email is marked 'no reply' (spam); "
                                                    "reject it instead of approving a reply")
    checks = replies.validate_draft(req.body, row["body"], a.classification.label,
                                    a.reply.response_type, _allowed_amounts(scoring.load_config()))
    draft_id = db.insert_draft(analysis_id, a.reply.response_type.value,
                               scoring.load_config().reply.tone, req.subject, req.body, "edited",
                               [c.model_dump() for c in checks], ["typed directly"])
    if not db.decide_approve(analysis_id, draft_id):
        raise HTTPException(status_code=409, detail="The decision changed while approving; reload and retry")
    return {**_get_or_404(analysis_id), "note": "Approved draft saved. Nothing was sent."}


@app.get("/api/analyses/{analysis_id}/drafts")
def list_drafts(analysis_id: int) -> dict:
    row = _get_or_404(analysis_id)
    label = Analysis.model_validate(row["analysis"]).classification.label
    return {"drafts": [_with_placeholders(d) for d in db.list_drafts(analysis_id)],
            "allowed_types": [t.value for t in replies.ALLOWED[label]],
            "tones": list(replies.TONES)}


@app.post("/api/analyses/{analysis_id}/drafts", status_code=201)
def regenerate(analysis_id: int, req: RegenerateRequest) -> dict:
    row = _get_or_404(analysis_id)
    _require_pending(row)
    a = Analysis.model_validate(row["analysis"])
    config = scoring.load_config()
    try:
        d = replies.generate(row["subject"], row["body"], a.deal, a.classification.label,
                             response_type=req.response_type, tone=req.tone or config.reply.tone,
                             creator_name=config.creator.display_name,
                             min_rate=config.creator.min_rate,
                             rate_currency=config.creator.currency,
                             completer=llm.get_completer() if req.use_llm else None)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    draft_id = db.insert_draft(analysis_id, d.response_type.value, d.tone, d.subject, d.body,
                               d.source, [c.model_dump() for c in d.checks], d.notes)
    return _with_placeholders(db.get_draft(draft_id))


def _require_pending(row: dict) -> None:
    if row["status"] != "pending_review":
        raise HTTPException(status_code=409, detail=f"This email is already {row['status']}. "
                                                    "Reopen it first to change the decision.")


def _draft_or_404(draft_id: int) -> dict:
    d = db.get_draft(draft_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    return d


@app.put("/api/drafts/{draft_id}")
def edit_draft(draft_id: int, req: ApproveRequest) -> dict:
    d = _draft_or_404(draft_id)
    if d["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"Draft is {d['status']}; regenerate or "
                                                    "create a new draft to change it")
    row = _get_or_404(d["analysis_id"])
    a = Analysis.model_validate(row["analysis"])
    checks = replies.validate_draft(req.body, row["body"], a.classification.label,
                                    ResponseType(d["response_type"]),
                                    _allowed_amounts(scoring.load_config()))
    if not db.update_draft(draft_id, req.subject, req.body, [c.model_dump() for c in checks]):
        raise HTTPException(status_code=409, detail="This draft was approved or superseded meanwhile; "
                                                    "your edit was not saved")
    return _with_placeholders(db.get_draft(draft_id))


@app.post("/api/drafts/{draft_id}/approve")
def approve_draft(draft_id: int) -> dict:
    d = _draft_or_404(draft_id)
    _require_pending(_get_or_404(d["analysis_id"]))
    if d["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"Draft v{d['version']} is {d['status']}; "
                                                    "only an open draft can be approved")
    if d["response_type"] == ResponseType.NO_REPLY.value:
        raise HTTPException(status_code=422, detail="This is a 'no reply' recommendation; "
                                                    "there is nothing to approve")
    blanks = replies.placeholders_in(d["body"])
    if blanks:
        raise HTTPException(status_code=422,
                            detail="Fill in " + ", ".join(blanks) + " before approving")
    if not db.decide_approve(d["analysis_id"], draft_id):
        raise HTTPException(status_code=409, detail="The decision changed while approving; reload and retry")
    return {"draft": _with_placeholders(db.get_draft(draft_id)),
            "analysis": _get_or_404(d["analysis_id"]),
            "note": "Approved and saved. Nothing was sent: copy it into your email client."}


@app.post("/api/analyses/{analysis_id}/reject")
def reject(analysis_id: int) -> dict:
    _require_pending(_get_or_404(analysis_id))
    if not db.decide_reject(analysis_id):
        raise HTTPException(status_code=409, detail="The decision changed while rejecting; reload and retry")
    return _get_or_404(analysis_id)


@app.post("/api/analyses/{analysis_id}/reopen")
def reopen(analysis_id: int) -> dict:
    row = _get_or_404(analysis_id)
    if row["status"] == "pending_review":
        raise HTTPException(status_code=409, detail="This email is already pending review")
    if not db.decide_reopen(analysis_id):
        raise HTTPException(status_code=409, detail="The decision changed while reopening; reload and retry")
    return _get_or_404(analysis_id)


@app.get("/api/analyses/{analysis_id}/history")
def history(analysis_id: int) -> list[dict]:
    _get_or_404(analysis_id)
    return db.list_decisions(analysis_id)


@app.get("/api/metrics")
def metrics() -> dict:
    """Every number is computed from stored records. Deal value only sums amounts stated in
    the emails, per currency (mixed currencies are never added together)."""
    rows = db.list_analyses()
    triage: dict[str, int] = {}
    priority: dict[str, int] = {"P1": 0, "P2": 0, "P3": 0, "P4": 0}
    status: dict[str, int] = {"pending_review": 0, "approved": 0, "rejected": 0}
    value: dict[str, float] = {}
    counted = without_amount = needs_review = awaiting = 0
    total_ms = 0.0
    for r in rows:
        a = r["analysis"]
        t = a["triage"]
        triage[t] = triage.get(t, 0) + 1
        priority[a["opportunity"]["priority"]] += 1
        status[r["status"]] += 1
        total_ms += a.get("total_ms", 0.0)
        pending = r["status"] == "pending_review"
        if pending and t != "spam" and (a["needs_human_review"] or t == "uncertain_needs_review"):
            needs_review += 1
        if pending and a["reply"]["response_type"] != "no_reply" and t != "spam":
            awaiting += 1
        if t in ("legitimate_opportunity", "uncertain_needs_review") and r["status"] != "rejected":
            amount = a["deal"]["budget_amount"]
            if amount is None:
                without_amount += 1
            else:
                cur = a["deal"]["currency"] or "unknown"
                value[cur] = value.get(cur, 0.0) + amount
                counted += 1
    return {
        "total_processed": len(rows),
        "legitimate": triage.get("legitimate_opportunity", 0),
        "needs_review": needs_review,
        "suspicious": triage.get("suspicious_possible_scam", 0),
        "spam": triage.get("spam", 0),
        "drafts_awaiting_approval": awaiting,
        "potential_value": {"by_currency": value, "deals_counted": counted,
                            "deals_without_amount": without_amount},
        "triage_counts": triage,
        "priority_counts": priority,
        "status_counts": status,
        "avg_processing_ms": round(total_ms / len(rows), 2) if rows else 0.0,
        "definitions": {
            "needs_review": "Pending emails (not spam) flagged for human review or uncertain",
            "potential_value": "Sum of compensation stated in legitimate or uncertain, "
                               "non-rejected emails; not a forecast",
            "drafts_awaiting_approval": "Pending emails (not spam) with a reply draft to approve",
        },
    }


@app.post("/api/demo/seed")
def seed_demo() -> dict:
    """Load the fictional synthetic emails from seed_data.py. Skips ones already loaded."""
    from seed_data import SYNTHETIC_EMAILS
    added = 0
    for e in SYNTHETIC_EMAILS:
        if db.find_duplicate(e["body"]) is not None:
            continue
        _create_analysis(AnalyzeRequest(**e))
        added += 1
    return {"added": added, "skipped": len(SYNTHETIC_EMAILS) - added,
            "note": "Synthetic, fictional data (example.com addresses)."}


@app.get("/api/settings")
def get_settings() -> dict:
    return scoring.load_config().model_dump()


@app.put("/api/settings")
def put_settings(changes: dict = Body(...)) -> dict:
    # Merge onto the stored settings: sections or fields left out keep their current values
    # (an empty or partial body no longer resets everything to defaults).
    merged = scoring.load_config().model_dump()
    for section, value in changes.items():
        if isinstance(value, dict) and isinstance(merged.get(section), dict):
            merged[section].update(value)
        else:
            merged[section] = value
    try:
        config = scoring.ScoringConfig.model_validate(merged)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=_safe_errors(exc.errors()))
    scoring.save_config(config)
    rescored = 0
    for row in db.list_analyses():
        previous = row["analysis"]
        fresh = analyze(row["body"], sender=row["sender"], subject=row["subject"],
                        email_id=row["email_id"], config=config)
        fresh.quality_checks += [q for q in Analysis.model_validate(previous).quality_checks
                                 if q.check == "duplicate_email"]
        fresh.needs_human_review = fresh.needs_human_review or previous["needs_human_review"]
        db.update_analysis(row["id"], fresh.model_dump(mode="json"))
        rescored += 1
    return {"settings": config.model_dump(), "rescored": rescored}


@app.get("/api/arena/export")
def arena_export() -> dict:
    return arena_payload()


@app.get("/api/arena/status")
def arena_status() -> dict:
    return arena.official_spec()


def arena_payload() -> dict:
    rows = sorted(db.list_analyses(), key=lambda r: r["id"])
    records = [arena.internal_record(r) for r in rows]
    spec = arena.official_spec()
    return {
        "official_format": spec["mapping_ready"],
        "status": spec["status"],
        "validation": arena.validate(records, required_fields=arena.INTERNAL_REQUIRED_FIELDS),
        "records": records,
        "schema_status": spec["status"],
    }
