# OVO DealPilot: Judge Simulation (Phase 14)

**These are estimated scores from an internal review, not official OVO scores.** The real
judges, rubric details and Arena results may differ. Evidence = files and tests in this repo.

## Provisional scorecard: **46 / 70**

| Category | Max | Estimate | Main reason for deductions |
|---|---|---|---|
| Real business value | 25 | **18** | Real problem, strong scam angle, drafts never auto-send. But no measured time savings with users, and accuracy only on synthetic data |
| End-to-end functionality | 15 | **9** | Full workflow works and persists; **Arena accuracy points not earned** (official format blocked) |
| Code and AI implementation | 15 | **10** | Clean modules, 221 tests, strong validation. But the AI layer was never run against a real model, so judges may see a rules engine |
| Demonstration | 10 | **7** | Workflow fits in 2:30 with deterministic data; **video not recorded yet** |
| Speed and ownership | 5 | **2** | **No git history yet**; heavy AI assistance (disclosed) |

### 1. Real business value: 18/25
- **Evidence:** triage into 4 classes with reasons and quotes; deal extraction; P1–P4 priority with a next
  step; scam warning signs with false-positive protection; replies that ask for contracts instead of
  committing; approval with an audit trail (`README.md`, `docs/AUDIT_REPORT.md`).
- **Deductions:** time savings are argued, not measured with people (−3). Accuracy is on fictional
  emails only: 77% / 88% held-out (−2). No integration with a real inbox, so it's paste-in only (−2).
- **Improve:** in the demo, time yourself triaging 5 emails by hand vs with DealPilot, and say the real number.

### 2. End-to-end: 9/15
- **Evidence:** ingestion → classification → extraction → scoring → risk → draft → approval → SQLite → export,
  verified by `tests/test_integration.py` and `e2e/test_e2e.py` (browser, all 9 steps).
- **Deductions:** the rubric puts Arena accuracy inside this category; the official format and evaluation
  aren't available, so those points are assumed lost (−5). No email-client integration (−1).
- **Improve:** get the starter kit; mapping is about 30 minutes with `arena.py` already in place.

### 3. Code and AI: 10/15
- **Evidence:** typed Pydantic models, separated modules, 221 backend + 14 frontend tests, grounding checks
  on every extracted value, LLM output validation, atomic DB decisions, no leaks (`docs/FINAL_HARDENING_REPORT.md`).
- **Deductions:** the LLM path is untested with a real model (−3). Judges looking for "AI" will mostly
  see deterministic rules (−2).
- **Improve:** run `evaluate.py --llm` with a real key and report the actual numbers, whatever they are.

### 4. Demo: 7/10
- **Evidence:** `docs/DEMO_SCRIPT.md` (2:30, exact narration), deterministic seed data, demo flow
  verified in a browser (see Phase 15 validation in `docs/VIDEO_RECORDING_CHECKLIST.md`).
- **Deductions:** not recorded, not rehearsed on the developer's machine (−3).

### 5. Speed and ownership: 2/5
- **Evidence:** dated reports in `docs/`, clear disclosure section in README.
- **Deductions:** no commits, so judges can't see the 36-hour build (−2); most code AI-written (−1, disclosed).
- **Improve:** commit now from your own account and keep committing at milestones; fill in the README
  disclosure placeholder honestly.

## Failure scenarios (run through the API, this session)
| # | Scenario | Result (after fixes) | Status |
|---|---|---|---|
| 1 | High-value offer | Legitimate, P1, score 100, "interested" reply asking for contract | PASS |
| 2 | Low-budget ($150) | Was P2 "worth pursuing" → now low value, P3/P4, decline/counter | **FIXED** |
| 3 | Suspicious payment | Suspicious, P4, verify reply. The $99 fee was miscounted as pay → fixed | **FIXED** |
| 4 | Spam | Spam, P4, no reply | PASS |
| 5 | Missing compensation | Needs review, budget null, reply asks for rate | PASS |
| 6 | Multiple deliverables | All 3 extracted, P1 | PASS |
| 7 | Conflicting deadlines | Flagged; reply was "interested" → now asks to confirm dates | **FIXED** |
| 8 | Ambiguous offer | Was a polite decline → now asks for details | **FIXED** |
| 9 | Invalid (empty) message | HTTP 422, nothing stored | PASS |
| 10 | AI provider failure (simulated) | Rules-only fallback, labelled, sent to human review | PASS |

Regression tests for 2, 3, 7, 8 added to `tests/test_audit.py`. Backend suite: **254 passed, 0 failed**.

## Five biggest weaknesses (ranked by judging impact)
| Rank | Weakness | Impact | Fix complexity | Who can fix |
|---|---|---|---|---|
| 1 | Official Arena format/accuracy missing | High (end-to-end points) | Low once kit exists | Organizers → 30 min mapping |
| 2 | AI never run against a real model | High (code/AI points) | Low: set a key, run the harness | You (needs an API key) |
| 3 | No git history | Medium (ownership points) | Very low | You: commit now |
| 4 | No recorded demo, untested on Windows | Medium (demo points, risk) | Low | You: follow the checklist |
| 5 | No measured time savings | Medium (business value) | Low | You: stopwatch 5 emails, quote the result |

None of these needs new features. All five are about evidence.

## Final recommendations (in order)
1. Run it on Windows and **commit**.
2. If you have an API key: `set DEALPILOT_LLM_PROVIDER=...` + key, run `python evaluate.py --llm`, put the real numbers in the README.
3. Record the demo using `docs/DEMO_SCRIPT.md` + `docs/VIDEO_RECORDING_CHECKLIST.md`.
4. Ask organizers for the starter kit one more time.
5. Submit with time to spare. Don't add features.
