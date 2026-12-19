# CTO-level audit: OVO DealPilot (Phase 18)

Date 2026-12-18 · Independent audit; issues documented in `AUDIT_FINDINGS_REGISTER.md`, not silently fixed.

## Executive summary
DealPilot is a well-tested local triage tool for brand-deal emails: classification, deal extraction,
fraud-risk scoring, opportunity scoring and editable reply drafts with an audit trail. The engineering is
solid for a 36-hour build (≈3,900 lines of backend Python, 257 backend tests, browser E2E). The main gaps
are not code quality but **unverifiable claims**: no official Arena format, no real-LLM run, no Windows run,
and no untouched held-out set.

## Verified strengths
- Human stays in control: drafts only, explicit approve/reject/reopen, atomic decisions, full history.
- Hostile-input safety: escaped rendering, parameterized SQL, size limits, CORS lockdown, injection-resistant grounding.
- Explainability: evidence per extracted field, factor-level scores, tiered risk signals ("warning signs, not proof").
- Reliability: graceful LLM fallback labelled in the UI, validate-before-write exports, data persists across restarts.
- Speed: <1 ms per email for the engine; ~6 ms per API analysis incl. DB write.
- Hygiene: no secrets, placeholder `.env.example`, synthetic example-domain data, clean dependency audits.

## Confirmed weaknesses
F-03 and F-04 fixed 2026-12-19 · F-07/F-08 small, now-contaminated eval sets · F-11 optional schema tests skipped.

## Critical vulnerabilities
None for the intended local use. **F-02 (no auth) becomes critical the moment the server is reachable from a network.**

## Provisional score
**46 / 70** on the non-spotlight criteria (unchanged from the judge simulation: this audit found no new
strengths that judges would see, and the Windows scripts are unverified). This is an estimate, not an official result.

## Release readiness
A local demo **Ready** · B GitHub **ready after 3 steps** · C Devpost **ready after video** · D Arena **BLOCKED** · E production **not suitable**.

## Prioritized corrections
1. ~~Run the Windows scripts~~ done 2026-12-19: all PASS on Windows 11.
2. Fill the README disclosure line; commit from your own GitHub account; secret-scan before push (F-09, F-10).
3. Record the demo video (local demo is ready).
4. ~~Fix F-03 and F-04~~ done 2026-12-19.
5. If an API key or Ollama is available: run `evaluate.py --llm` once and record it (F-06).
6. Ask the organizers once more for the starter kit; Arena stays BLOCKED until then (F-01).
7. Before any hosting: authentication and remove the seed endpoint (F-02).
