# OVO DealPilot: Final Hardening Report (Phase 13)

Date: 2026-12-18 · Environment: cloud Linux, Python 3.13, Node 22, headless Chrome.
Only tests that actually ran are reported. **Not a production system**: no authentication,
single SQLite file, not run on Windows, no real LLM tested.

## Components verified to exist
Classification, extraction, scoring, scam-risk, reply generation, approval workflow, React
dashboard, FastAPI backend, SQLite, arena export: all present and exercised by tests.

## Files inspected
`backend/`: `main.py`, `db.py`, `core.py`, `risk.py`, `scoring.py`, `replies.py`, `llm.py`,
`arena.py`, `schemas.py`, `export_arena.py`, `seed_data.py`, all `tests/`.
`frontend/src/`: `App.tsx`, `api.ts`, `types.ts`, `components/*`, `pages/*`. `e2e/test_e2e.py`, `.gitignore`, `.env.example`.

## Files modified in this phase
| File | Change |
|---|---|
| `backend/db.py` | Atomic decision functions (`decide_approve/reject/reopen`), `decisions` audit table, atomic analysis+draft insert, conditional draft edits, `PRAGMA foreign_keys=ON`, rollback on error, one-time schema init, `body_hash` index; removed the old non-atomic functions |
| `backend/main.py` | Uses the atomic operations (409 on conflicts), `GET /api/analyses/{id}/history`, 1 MB request limit (413) |
| `backend/core.py`, `schemas.py` | `analysis_mode` (rules_only / rules_plus_llm / rules_fallback); AI failure → flagged for human review |
| `backend/llm.py`, `risk.py`, `replies.py` | One retry for transient AI errors (timeout, connection, 429, 5xx); none for auth errors |
| `backend/benchmark.py` | New: repeatable performance benchmark |
| `backend/tests/test_hardening.py` (+9), `test_llm.py` (+5) | New tests |
| `frontend/src/…` | "AI unavailable / AI-assisted" badges; decision history in the Checks tab |
| `e2e/test_e2e.py` | Also checks the audit trail after approval |

## Defects found and fixed
| Priority | Defect | Fix | Verified by |
|---|---|---|---|
| Critical | Approve wrote the draft and the email status in **separate connections**: a crash or concurrent click could leave them disagreeing | Single transaction with conditional updates | 4 concurrent approvals → exactly 1 × 200, 3 × 409, one approved draft |
| Critical | Approve vs reject at the same moment could both apply | Same: second one gets 409 | concurrent approve+reject test |
| High | Analysis and its first draft saved separately (possible email without a draft) | One transaction | forced draft-insert failure → nothing stored |
| High | Foreign keys not enforced (SQLite default) | `PRAGMA foreign_keys=ON` | orphan draft insert raises IntegrityError |
| High | No audit trail: decisions overwrote each other | `decisions` table + history endpoint + UI | approve→reopen→reject→reopen recorded in order |
| Medium | An edit could be silently overwritten by a concurrent approval | Edits only apply to open drafts (409 otherwise) | edit-after-approve test |
| Medium | AI failures fell back to rules **without** saying so prominently | `analysis_mode=rules_fallback`, human review required, red badge in UI | `test_ai_failure_is_labelled_and_sent_to_review` |
| Medium | No retry for transient AI errors | One retry; auth errors not retried | 3 retry tests |
| Low | No overall request size limit | 1 MB → 413 JSON | oversized request test |

Earlier phases' fixes: see `INTEGRATION_REPORT.md`, `ARENA_VALIDATION_REPORT.md`, `AUDIT_REPORT.md`.

## Security findings
| Check | Result |
|---|---|
| Hardcoded keys / credentials in source | **PASS**: none found (pattern scan) |
| `.env`, `*.db`, `settings.json`, key files git-ignored | **PASS**: verified with `git check-ignore` |
| `.env.example` placeholders only | **PASS** |
| Error responses leak env vars / stack traces | **PASS**: tested with a fake secret in the environment |
| Sensitive logging | **PASS**: logs record error type + route only |
| SQL injection | **PASS**: all queries parameterised |
| XSS (raw HTML rendering) | **PASS**: none in React code |
| Links in emails opened | **PASS**: never (network blocked in test) |
| Unrestricted endpoints | **BY DESIGN, NOT FIXED**: no auth; `POST /api/demo/seed` is open. Fine for a local demo; would need auth before any shared deployment |
| Dependency configuration | **PASS**: backend pinned; frontend lockfile |

## Performance (measured, `python benchmark.py`; this machine; rules only, no LLM)
| Operation | n | avg | median | p95 | errors | throughput |
|---|---|---|---|---|---|---|
| Analyze one email (engine) | 1000 | 0.78 ms | 0.79 ms | 1.11 ms | 0% | 1275/s |
| Batch of 58 emails (engine) | 20 | 46.7 ms | 46.8 ms | 47.4 ms | 0% | 21 batches/s |
| `POST /api/analyze` incl. DB + draft | 300 | 6.1 ms | 5.9 ms | 6.7 ms | 0% | 163/s |
| `GET /api/analyses` (300 records) | 50 | 20.0 ms | 18.7 ms | 41.6 ms | 0% | 50/s |
| `GET /api/metrics` (300 records) | 50 | 14.2 ms | 12.4 ms | 30.5 ms | 0% | 71/s |
| `GET /api/arena/export` (300 records) | 20 | 26.2 ms | 24.8 ms | 41.4 ms | 0% | 38/s |
| Regenerate draft (template) | 100 | 4.5 ms | 4.4 ms | 4.9 ms | 0% | 224/s |
| Dashboard overview ready (browser, 300 emails, dev server) | 5 | | 318 ms | max 377 ms | 0 page errors | |
| Inbox list rendered (browser, 300 emails) | 5 | | 260 ms | max 276 ms | | |

No confirmed bottleneck at this scale, so no optimisation beyond one-time schema init and an index.
**AI response generation with a real LLM: NOT TESTED** (no provider). Real model latency would dominate.

## Test results (this run)
| Suite | Result |
|---|---|
| Backend `python -m pytest -q` | **PASS: 254 passed, 0 failed** |
| Frontend unit `npm test` | **PASS: 14 passed** |
| Frontend build `npm run build` | **PASS** |
| Integration (API, `test_integration.py`) | **PASS: 9 passed** (included above) |
| Browser E2E (`e2e/test_e2e.py`, all 9 workflow steps + audit trail) | **PASS: 1 passed** |

## Competition readiness checklist
| # | Item | Status |
|---|---|---|
| 1 | Backend starts | PASS (uvicorn, this environment) |
| 2 | Frontend starts | PASS (vite dev server) |
| 3 | Synthetic emails processed | PASS |
| 4 | Classifications shown | PASS (browser) |
| 5 | Deal info extracted | PASS |
| 6 | Opportunity scores | PASS |
| 7 | Risk assessments shown | PASS (browser) |
| 8 | Reply drafts generated | PASS (templates) · BLOCKED (real LLM) |
| 9 | Human approval works | PASS (incl. concurrency + audit trail) |
| 10 | Arena answers exported | PASS (internal format) · **BLOCKED (official schema)** |
| 11 | README accurate | PASS (updated to this build) |
| 12 | Reliable demo | PASS here · **NOT TESTED on the developer's Windows machine** |

## Arena compatibility status
**BLOCKED.** The official starter kit/schema was not available, so the official format is not
implemented and output is never described as officially validated. See `arena/README.md`.

## Remaining known limitations
1. Not run on Windows 11 (highest remaining risk).
2. Official Arena format blocked; real LLM untested.
3. No authentication / rate limiting; single-user SQLite.
5. Accuracy figures are on synthetic data only (77% / 88% held-out).
