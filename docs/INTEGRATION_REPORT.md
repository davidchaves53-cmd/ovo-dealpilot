# OVO DealPilot: Integration Report

Date: 2026-12-18 · Scope: full workflow from synthetic email to saved human decision.

## Workflow verified end to end

| Step | Where it happens | Verified by |
|---|---|---|
| 1. Load synthetic email | Compose form / `POST /api/demo/seed` (fictional `example.com` data) | API + browser |
| 2. Classify | `core.classify` → triage (legitimate / review / suspicious / spam) | API |
| 3. Extract deal info | `core.extract_deal` (+ optional grounded LLM assist) | API |
| 4. Evaluate opportunity | `scoring.evaluate` (6 factors, value × risk, P1–P4) | API |
| 5. Screen for scams | `risk.assess` (tiered indicators, links never opened) | API |
| 6. Draft response | `replies.generate` → stored as draft v1 in `drafts` table | API |
| 7. Display in dashboard | React app reads `/api/analyses`, `/api/metrics`, `/api/.../drafts` | browser |
| 8. Human review and edit | Regenerate (type/tone), edit, re-validate | API + browser |
| 9. Save decision and draft | Approve / reject / reopen → `analyses.status`, `final_*`, draft status | API + browser |

## Broken connections found and fixed

| # | Problem | Fix |
|---|---|---|
| A | A rejected email could still be approved via its old draft | Decisions only change from `pending_review`; 409 otherwise |
| B | Rejecting an approved email left an "approved" draft behind | Reject only from pending; open drafts are superseded on reject |
| C | A superseded draft could be approved | Only open drafts (`draft`) can be approved |
| D | Spam "no reply" could be approved via `POST /api/analyses/{id}/approve` | 422 on both approve endpoints |
| E | Arena export used the first template, not the approved text, and had no decision | Export includes `review_status`; reply is the human-approved text when present |
| F | New dashboard had no arena export (lost in redesign) | "Export" button + `python export_arena.py` (see Arena section) |
| G | No way to undo a decision | `POST /api/analyses/{id}/reopen` + Reopen button; restores the latest draft |
| H | Draft editor didn't refresh after approve/reject elsewhere | Editor reloads when the decision changes; locked when not pending |
| I | Unhandled errors returned plain text | JSON 500 handler; logs error type and route only, never email content |

## Consistency rules (checked after every action in the tests)

- Every analysis has at least one draft; versions are sequential.
- `approved` ⇒ exactly one approved draft, and its text equals the saved final text and the arena reply.
- `pending_review` or `rejected` ⇒ no approved draft; `rejected` ⇒ all drafts superseded.
- Metrics, record list and arena export always count the same emails.
- Changing settings re-scores emails but never changes decisions or drafts.

## Test results (this run)

- Backend: **168 passed, 0 failed** (`cd backend && python -m pytest -q`), incl. 9 integration and 14 arena tests.
- Frontend unit: **14 passed** (`cd frontend && npm test`); production build clean.
- Browser E2E: **1 passed** (`e2e/test_e2e.py`: all 9 steps through the real UI; skips if servers or Playwright are absent).
- Scans: no mocked/random data in the frontend; no secrets; no email addresses outside `example.com`.

## Arena integration

**Official mapping: BLOCKED.** The starter kit was searched for (web and local Downloads) and not
found. Per the rules, the format was not invented. Built instead (`backend/arena.py`,
`backend/export_arena.py`, `arena/README.md`):
- internal export `arena/internal_export.json`; `arena/answers.json` is only written by an
  official mapper or an explicit `--force-answers` (labelled internal format);
- schema-independent validation: JSON parse, duplicates, missing/extra records, input order,
  required fields; official JSON Schema validation runs automatically once the kit's schema is
  in `arena/official/` (needs `pip install jsonschema`);
- batch export from an input file, preserving input order;
- 14 tests (`tests/test_arena.py`). No Arena accuracy is claimed.

## Known limitations

- Official Arena mapping is blocked until the starter kit is available (see above).
- LLM paths are tested with fake providers only (no API keys used).
- Confidence values are heuristic, not statistically calibrated (labelled as such in the UI).
