# Release readiness (Phase 18)

## Test results recorded during this audit (Linux, Python 3.13, Node 22)
| Suite | Command | Result |
|---|---|---|
| Backend | `cd backend; python -m pytest -q` | **260 passed** (after F-03/F-04 fixes) |
| Backend, fresh venv from pinned requirements | `pytest -q` | 255 passed, 2 skipped (optional jsonschema), 1 deprecation warning |
| Frontend unit | `cd frontend; npm test` | **14 passed** |
| Frontend build | `npm run build` | ✔ built |
| Browser E2E | `python -m pytest e2e -q` (both servers running) | **1 passed** |
| 12-step workflow incl. restart persistence and export | Playwright + curl | 12/12 PASS |
| Windows PowerShell scripts | `.\scripts\setup_windows.ps1`, `.\scripts\run_tests.ps1` on Windows 11 | **PASS** (Python 3.10.11, Node 26.15.1) |
| Real LLM | — | **NOT TESTED** |

## Readiness by target
| Target | Rating | Why |
|---|---|---|
| A. Local demo / video | **Ready** | All suites pass; synthetic data; drafts only |
| B. Public GitHub repo | **Ready after 3 steps** | Fill README disclosure placeholder (F-10), commit from your own account (F-09), run secret scan before push |
| C. Devpost submission | **Ready after A + B + video** | Windows setup and tests verified (F-05 resolved) |
| D. Official Arena submission | **BLOCKED** | No official format/schema/IDs (F-01) |
| E. Production use | **Not suitable** | No auth (F-02), no real-model validation (F-06), small eval sets |
