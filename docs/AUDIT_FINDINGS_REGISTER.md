# Audit findings register (Phase 18)

Independent audit, 2026-12-18. Findings are documented, **not fixed** during the audit.
Severity: Critical / High / Medium / Low / Info. Status: Open unless noted.

| ID | Severity | Area | Finding | Evidence | Recommended correction |
|---|---|---|---|---|---|
| F-01 | Blocker (submission) | Arena | Official Arena format cannot be produced: no starter kit, schema or ID field | `export_arena.py` → "Official format: blocked: official starter kit not available" | Get the kit from organizers; plug `OFFICIAL_MAPPER`/`OFFICIAL_ID_FIELD`; run `--check` |
| F-02 | High (if exposed) | Security | No authentication or rate limiting on any endpoint, incl. `POST /api/demo/seed` and `PUT /api/settings` | Both return 200 unauthenticated; no auth/limit code found | Acceptable for the local single-user demo (server binds 127.0.0.1). Before any hosting: API key or login, and remove/guard the seed endpoint |
| F-03 | Medium · **Fixed 2026-12-19** | Data integrity | `PUT /api/settings` with a partial or empty body silently resets every omitted setting to defaults and re-scores all emails | Set `min_rate=2500`, then `PUT {}` → `min_rate None` | Merge onto stored config (PATCH semantics) or require the full object; the UI always sends the full object, so the demo isn't affected |
| F-04 | Low · **Fixed 2026-12-19** | Privacy | 422 validation errors echo the submitted input (FastAPI default), so up to ~1 MB of email text can be reflected | 5,000-emoji subject → error body contains the input | Custom `RequestValidationError` handler that drops `input` |
| F-05 | High (claims) · **Resolved 2026-12-19** | Platform | Windows scripts never executed on Windows; only static checks plus equivalent steps on Linux | `docs/WINDOWS_DEPLOYMENT_REPORT.md` | David runs `setup_windows.ps1` + `run_tests.ps1` on his laptop before claiming Windows support |
| F-06 | High (claims) | AI | Real LLM path (OpenAI/Anthropic/Ollama) never run against a live model; only mocked tests | `tests/test_llm.py` uses mocks | Run `evaluate.py --llm` with a real key or Ollama; record results |
| F-07 | Medium | AI accuracy | No untouched held-out set remains. v1 (77%) and v2 (88%) were first-run held-out results; both were then used for fixes and now score 100% (dev) | `evaluate.py` on both → 100% | Label a fresh set (≥30) before reporting any new accuracy; quote 77% / 88% only as first-run results |
| F-08 | Medium | AI accuracy | Small evaluation sets (30 + 16) and confidence is heuristic, not calibrated | LABELING_GUIDE, README | State limits (already in README); grow the set if time allows |
| F-09 | Low | Repo | No git history in the build workspace; commits must come from David's account | Not a git repo | Init repo, commit in logical steps, run the secret scan before push |
| F-10 | Low | Docs | README AI disclosure still has a placeholder for other tools | README line "[Add any other AI tools…]" | David fills or deletes it |
| F-11 | Low | Tests | 2 tests skip without optional `jsonschema`; a Starlette deprecation warning about `httpx` appears in a fresh venv | Fresh venv: 255 passed, 2 skipped, 1 warning | Optional: add `jsonschema` to requirements; harmless otherwise |
| F-13 | Medium · **Fixed 2026-12-19** | Repo | Stale Streamlit prototype (`app.py`, `core.py`, `schemas.py`, `requirements.txt`, `tests/`) left in the project root and shipped in the zip; root `requirements.txt` installed Streamlit | Found while unpacking on Windows | Moved out of the project (kept outside the repo, not deleted) |
| F-12 | Info | Data at rest | SQLite file is unencrypted with default file permissions | `-rw-r--r--` | Fine for synthetic demo data; never load real inboxes |

## Checks that found no issue
SQL injection (parameterized queries only; bad IDs → 422/404) · stored XSS (React escapes; no `dangerouslySetInnerHTML`) ·
CORS (foreign origin gets no allow header) · oversize body (413 at 1 MB) · malformed/empty input (422) ·
prompt injection in email ("ignore previous instructions…" → flagged suspicious, sent to review, nothing executed) ·
concurrent approvals (8 parallel → 1×200, 7×409, 1 audit row) · no email-sending code anywhere · no logging of bodies or keys ·
secret-pattern scan clean · only `example.com`-style addresses · `npm audit` 0 vulnerabilities · `pip-audit` no known vulnerabilities.

## Corrections after the audit (2026-12-19, approved by David)
- **F-03 fixed:** `PUT /api/settings` now merges onto the stored settings; omitted sections and fields keep their values. Invalid values → 422 and nothing is saved.
- **F-04 fixed:** 422 responses keep `type`, `loc`, `msg` only; submitted text is never echoed.
- Tests added: `test_partial_settings_update_keeps_other_values`, `test_invalid_settings_rejected_without_saving`, `test_validation_errors_do_not_echo_input`. Backend suite: **260 passed**; E2E and Vitest still pass.
- **F-13 fixed:** stale prototype files moved out of the project root; the package now has only `backend/`, `frontend/`, `scripts/`, `docs/`, `e2e/`, `arena/`.
- **F-05 resolved:** Verified on David's Windows 11 PC (2026-12-19): setup_windows.ps1 and run_tests.ps1 PASS (backend tests, frontend tests, frontend build) with Python 3.10.11 and Node 26.15.1.
