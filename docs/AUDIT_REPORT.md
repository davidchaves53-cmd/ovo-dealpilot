# OVO DealPilot: Competition-Readiness Audit

Date: 2026-12-18 · Environment: cloud Linux, Python 3.13, Node 22. Every result comes from a test or
command run in this session. **Not production-ready**: there is no authentication, it runs on a
single SQLite file, and it has not been tested with a real LLM or on Windows. It is a working demo.

## Results by area

| # | Area | Result | Evidence |
|---|---|---|---|
| 1 | Backend functionality | **PASS** | 206 backend tests pass |
| 2 | Frontend functionality | **PASS** | 14 unit tests, clean build, browser E2E of all 9 workflow steps |
| 3 | Database operations | **PASS** | Decision rules + consistency checks after every action (`test_integration.py`) |
| 4 | Email classification | **PASS** (synthetic) | Held-out: 77% (v1) then 88% (v2) triage accuracy; see ARENA_VALIDATION_REPORT |
| 5 | Deal extraction | **PASS** (synthetic), gaps listed | Held-out v2: brand 100%, budget 93%, currency 100% |
| 6 | Scam-risk assessment | **PASS** (synthetic) | Held-out suspicious precision 100%; false-positive protections tested |
| 7 | Opportunity scoring | **PASS** | 25 scoring tests incl. weights, caps, negated terms |
| 8 | AI response generation, templates | **PASS** | 34 reply tests; replies never invent facts or commit |
| 8b | AI response generation, real LLM | **BLOCKED** | No provider credentials; only simulated LLMs tested |
| 9 | Human approval flow | **PASS** | approve / reject / reopen guards, placeholder blocking, nothing ever sent |
| 10 | Arena export, internal | **PASS** | Validation, ordering, missing/extra checks (`test_arena.py`) |
| 10b | Arena export, official format | **BLOCKED** | Starter kit not available; format not invented |
| 11 | Security | **PASS**, with scope limits | No secrets, `.env` ignored (verified with `git check-ignore`), no raw HTML rendering, parameterised SQL, links never opened, errors don't leak content. **No authentication or rate limiting** (out of hackathon scope) |
| 12 | Error handling | **PASS** | 422 / 404 / 409 / JSON 500 paths tested; nothing stored on invalid input |
| 13 | Automated testing | **PASS** | 206 backend + 14 frontend + 1 E2E; harness tests |
| 14 | Reproducibility | **PARTIAL** | Pinned backend deps, lockfile for frontend, seed data, eval harness. README not yet written (next step). **Not run on Windows** |

## Scenario results

| Scenario | Result | Test |
|---|---|---|
| Legitimate offers | PASS | `test_audit.py::test_legitimate_offer`, held-out sets |
| Suspicious messages | PASS | `test_suspicious_message`, `test_risk.py` (30 tests) |
| Spam | PASS | `test_spam` |
| Missing budgets | PASS | `test_missing_budget`: null, asked for, score capped |
| Missing deadlines | PASS | `test_missing_deadline`: factor marked unknown |
| Unusual compensation formats | PASS (after fixes) | 9 formats + range + per-unit + words |
| Duplicate emails | PASS | `test_duplicate_email` |
| Invalid input | PASS | 7 malformed payloads → 422 |
| Empty emails | PASS | 3 variants → 422, nothing stored |
| LLM service failures | PASS (simulated only) | timeout, auth error, garbage, invented facts → rules fallback; transient errors retried once, auth errors not retried |
| Real LLM behaviour | BLOCKED | no credentials |
| Windows 11 install | NOT TESTED | needs the developer's machine |
| Load / concurrency | NOT TESTED | single-user demo |

## Defects found and fixed in this audit
1. `CA$2,000` / `A$1,800` were labelled **USD** (wrong currency): now CAD / AUD.
2. European formats (`1.200 €`, `1.250,50 EUR`) not recognised: now parsed.
3. Budget ranges (`$3,000-$5,000`) reported as "conflicting amounts": now a range using the lower bound.
4. Per-unit rates lost their unit (`$500 per post` shown as `$500`): unit kept.
5. Backend dependencies unpinned: pinned to the versions the tests passed with.

(Defects found earlier by the evaluation and integration phases are listed in
`ARENA_VALIDATION_REPORT.md` and `INTEGRATION_REPORT.md`.)

## Open items, in priority order
1. **Run on the developer's Windows 11 machine** (never done; highest risk).
2. Write README (next task).
3. Official Arena mapping: blocked on the starter kit.
4. Real LLM test: blocked on credentials.
5. Known extraction gaps: amounts written in words, non-ISO tokens (USDT), vague timeframes.
