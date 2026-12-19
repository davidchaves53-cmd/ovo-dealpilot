# Windows 11 deployment (Phase 17)

Date: 2026-12-18, updated 2026-12-19. **Verified on David's Windows 11 PC (2026-12-19): setup_windows.ps1 and run_tests.ps1 PASS (backend tests, frontend tests, frontend build) with Python 3.10.11 and Node 26.15.1.**
Found on that machine and fixed: `powershell`/`winget` not on PATH (scripts are now run in-session with
`Set-ExecutionPolicy -Scope Process Bypass`), Node.js missing (installed by David), FastAPI 0.168 needs Python 3.11+
(requirements now pick FastAPI 0.162.5 on Python 3.10).

## Files
| File | Purpose |
|---|---|
| `scripts/setup_windows.ps1` | Checks Python ≥3.10 (skips the Microsoft Store stub), Node ≥20.19/22.12, npm; creates `backend\.venv`; installs pinned Python packages and `npm ci`; copies `.env.example` → `.env` only if missing; never touches the database |
| `scripts/start_backend.ps1` | Checks venv + packages + free port; runs `uvicorn main:app` on 127.0.0.1:8000 from `backend`; shows URLs; never prints keys; `-Reload`, `-Port` options |
| `scripts/start_frontend.ps1` | Checks `node_modules` + free port; warns if the API isn't answering; runs `npm.cmd run dev` |
| `scripts/run_tests.ps1` | pytest + vitest + build (+ optional `-E2E`); PASS/FAIL/SKIPPED summary; exit code 1 on any failure |

Design choices: venv Python called directly (no activation, so execution policy doesn't matter
for the venv); `npm.cmd` instead of `npm.ps1`; every path built with `Join-Path` and passed with
`-LiteralPath` (spaces safe); no admin rights; no global installs; ASCII-only files (Windows PowerShell 5.1 safe).

## Compatibility defects found and fixed
| Defect | Fix |
|---|---|
| Backend never loaded `.env` although the README said to use it | `backend/envfile.py` (no dependency); terminal variables win; values never printed |
| Vite proxy to `localhost`: Node on Windows resolves to IPv6 `::1`, uvicorn listens on IPv4 | Proxy targets `127.0.0.1:8000` (override `DEALPILOT_API_URL`); `strictPort` |
| Database and settings created in whatever folder the server was started from | Defaults are now next to the backend code |
| Ollama default `localhost` (same IPv6 risk) | `127.0.0.1:11434` |
| One JSON write without explicit encoding | `encoding="utf-8"` |

## Verification performed (Linux, script-equivalent steps)
| Check | Status |
|---|---|
| Static checks: ASCII only, balanced braces, no hardcoded user paths, no admin calls | PASS |
| Fresh venv from pinned `requirements.txt`; test suite inside it | PASS (255 passed, 2 skipped: optional `jsonschema`) |
| Backend started as the script does (`python -m uvicorn main:app --host 127.0.0.1`) | PASS |
| Frontend `npm run dev` proxying through 127.0.0.1 | PASS |
| Workflow: load samples → classify → extract → scam check → draft → edit → approve → audit history | PASS (browser) |
| Database persistence across a backend restart (default path) | PASS |
| Internal arena export | PASS · official format **BLOCKED** |
| Running setup + tests on Windows 11 | **PASS** (David's PC) |
| start_backend + start_frontend on Windows 11; dashboard at localhost:5173 with 12 sample emails, API connected | **PASS** (David's PC, 2026-12-19) |
| Ollama / CUDA on the RTX 5060 | **NOT TESTED** (documented in README; no model downloaded) |
