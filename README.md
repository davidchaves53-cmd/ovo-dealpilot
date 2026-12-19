# OVO DealPilot

**Every brand email triaged, explained and answered in under 5 minutes.**
OVO Hack 48 · Track: *Reply in 5 Minutes* · Solo entry by David Chaves

---

## The problem

Creators and their talent managers get a steady stream of "brand partnership" emails. A few are
well-paid deals; many are vague, low-value or spam; some are scams built to look like real brands
(upfront "activation fees", login requests, lookalike domains, crypto or gift-card payments).
Sorting them by hand is slow, and replying late loses deals while replying carelessly to a scam
costs money.

## What DealPilot does

Paste (or load) a brand email and DealPilot, in about a millisecond and without any AI service:

1. **Classifies** it: legitimate opportunity · needs review · suspicious (possible scam) · spam
2. **Extracts deal details**: brand, compensation and currency, deliverables, platforms, deadlines,
   usage rights, creator requirements, contact. Anything not in the email stays empty.
3. **Scores the opportunity** 0–100 from six explained factors, adjusts it for scam risk, and assigns
   a priority (P1 pursue now → P4 do not pursue) with a concrete next step
4. **Screens for scams** with tiered, explained warning signs (warning signs, never "proof"),
   while protecting legitimate deals from false alarms
5. **Drafts a reply** (positive, request details, counteroffer, polite decline, or ask for
   verification) in your chosen tone, using only facts from the email and your own settings
6. **Waits for a human**: you edit, regenerate, approve, reject or reopen. Every decision is
   logged in an audit trail. **DealPilot never sends email.**

Everything shows up in a dashboard: an executive overview (all numbers computed from stored
emails), a filterable inbox, a detail view with the AI's reasoning and quoted evidence, and the
response editor.

## How AI is used (and where it isn't)

- **Core analysis is deterministic** (rules written in Python): fast, explainable, works offline,
  and is the fallback whenever an AI service fails.
- **Optional LLM layer** (OpenAI, Anthropic or local Ollama, chosen by environment variable):
  - fills extraction fields the rules missed. Every value must appear word-for-word in the
    email, or it is thrown away;
  - adds quoted observations to ambiguous scam checks (it can't make an email "suspicious" on its own);
  - rewrites reply drafts in a tone. Rewrites that add amounts, dates, links, contacts or
    commitments not in the email are rejected and the template is used instead.
- Emails are treated as untrusted data: text that tries to instruct an AI is flagged as a risk signal.
- **Status:** the LLM layer has been tested only with simulated providers. No real model was
  available during the build (see *Known limitations*).

## Architecture

```
frontend/  React + TypeScript + Vite + Tailwind  ──HTTP──►  backend/  FastAPI
                                                              │
   Overview · Inbox · Detail · Reply editor · Settings        ├─ core.py      extraction, classification, quality checks, pipeline
                                                              ├─ risk.py      fraud-risk indicators (links never opened)
                                                              ├─ scoring.py   opportunity evaluation + settings
                                                              ├─ replies.py   reply drafts, tones, LLM validation
                                                              ├─ llm.py       optional provider layer (grounded output only)
                                                              ├─ arena.py     export + validation (official mapping blocked)
                                                              ├─ db.py        SQLite: analyses + draft versions
                                                              └─ main.py      REST API (docs at /docs)
```

Pipeline per email (each stage timed): extraction → optional LLM assist → scam screening → intent →
classification → evidence → opportunity score → reply draft → quality checks.

## Install and run (Windows 11)

Requirements: **Python 3.10 or 3.13** (both tested on Linux; 3.11/3.12 should work), **Node.js 22 LTS**
(Vite needs 20.19+ or 22.12+). No admin rights needed. Scripts work from any folder, including paths with spaces.

```powershell
cd "$HOME\Downloads\OVO_DealPilot_final"        # or wherever you unzipped it
Set-ExecutionPolicy -Scope Process Bypass -Force   # this window only; no admin needed
.\scripts\setup_windows.ps1        # once: venv + packages, safe .env
.\scripts\run_tests.ps1            # all tests (add -E2E for the browser test)
.\scripts\start_backend.ps1        # terminal 1 -> http://localhost:8000/docs
.\scripts\start_frontend.ps1       # terminal 2 (run the Set-ExecutionPolicy line there too) -> http://localhost:5173
```
The `Set-ExecutionPolicy -Scope Process` line lasts only until that window closes (Windows blocks
unsigned scripts by default). It also works where `powershell` itself is not on PATH.
Setup never overwrites `.env` and never touches `backend\dealpilot.db`.

<details><summary>Manual commands (without the scripts)</summary>

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000
# second terminal
cd frontend
npm.cmd ci
npm.cmd run dev
```
</details>

Open http://localhost:5173 and click **Load sample data** (12 fictional emails), or **New email**.

## Configuration (optional)

The backend reads `.env` in the project root automatically (setup creates it from `.env.example`
if missing). Variables set in the terminal override the file. **Never commit `.env`** (it is git-ignored).

| Variable | Default | Purpose |
|---|---|---|
| `DEALPILOT_LLM_PROVIDER` | `none` | `none`, `openai`, `anthropic` or `ollama` |
| `DEALPILOT_LLM_MODEL` | – | model name for the provider |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | – | only for that provider |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | local Ollama |
| `DEALPILOT_DB` | `backend\dealpilot.db` | SQLite file |
| `DEALPILOT_SETTINGS` | `backend\settings.json` | scoring weights, creator profile, risk thresholds |
| `DEALPILOT_API_URL` | `http://127.0.0.1:8000` | where the dashboard's dev server sends API calls |
| `DEALPILOT_CORS_ORIGINS` | `http://localhost:5173` | allowed frontend origin |

PowerShell example: `$env:DEALPILOT_LLM_PROVIDER="anthropic"; $env:ANTHROPIC_API_KEY="..."; $env:DEALPILOT_LLM_MODEL="..."`

### Local LLM with Ollama (optional, GPU)

DealPilot works fully offline without any model. To try the optional LLM layer locally:
1. Install Ollama for Windows from ollama.com, with a current NVIDIA driver.
2. Pull a model yourself (several GB; DealPilot never downloads models). A 7–8B model is a sensible size for an 8 GB GPU, e.g. `ollama pull llama3.1:8b`.
3. In `.env`: `DEALPILOT_LLM_PROVIDER=ollama` and `DEALPILOT_LLM_MODEL=llama3.1:8b`, then restart the backend.
4. Check it's really using the GPU: while a request runs, `ollama ps` should show GPU in the PROCESSOR column.
5. Measure it: `backend\.venv\Scripts\python backend\evaluate.py --llm --dataset backend\eval\heldout_v2.json`.

The rules engine always remains the fallback: if Ollama is off or fails, results are labelled
"AI unavailable: rules-only result" and sent to human review. **Status: not tested with a real
model (Ollama/GPU not available in the build environment).**

Creator profile, minimum rate, reply tone, factor weights and fraud-risk thresholds are edited in
the app under **Settings**; saving re-scores the inbox.

## Testing

```powershell
cd backend;  python -m pytest -q          # 260 tests (unit, API, integration, audit, hardening)
cd frontend; npm test                     # 14 tests (filter/sort/format logic)
cd frontend; npm run build                # type-check + production build
```
Optional browser end-to-end test (needs both servers running on a fresh database):
```powershell
pip install playwright; python -m playwright install chromium
python -m pytest e2e -q
```
Accuracy harness (synthetic labeled data, not official):
```powershell
cd backend; python evaluate.py --dataset eval\heldout_v2.json
```

## How Arena answers are generated

**The official OVO starter kit was not available during the build, so the official Arena format is
not implemented and no Arena accuracy is claimed.** What exists:

```powershell
cd backend
python export_arena.py            # -> arena\internal_export.json (DealPilot's own format) + validation
python export_arena.py --check    # validate only
```
Validation checks JSON parsing, duplicate IDs, missing/extra records, input order and required
fields. When the kit is available: put its files in `arena\official\`, write the mapping in
`backend\arena.py` (`OFFICIAL_MAPPER`), and the same command writes `arena\answers.json` and
validates it against the official schema. Steps: `arena\README.md`. A clearly-labelled fallback
(`--force-answers`) writes `answers.json` in the internal format.

## Performance (measured, `python backend/benchmark.py`)

About 0.8 ms per email in the analysis engine and about 6 ms per API call including saving (medians,
rules only, cloud test machine). The dashboard is ready in about 0.3 s with 300 emails. Real-LLM
latency is not included (not tested).

## Results (measured, synthetic data)

On fictional emails labeled before each run (`backend/eval/`): **77%** triage accuracy on a first
held-out set (30 emails), **88%** on a second held-out set (16 emails) after fixing the defects the
first set exposed. These are not official or real-world accuracy figures. Details and per-class
precision/recall: `docs/ARENA_VALIDATION_REPORT.md`.

## Known limitations

- Official Arena format: blocked until the starter kit is available.
- LLM features tested only with simulated providers.
- Confidence values are rule-based estimates, not statistically calibrated (labelled in the UI).
- Extraction gaps: amounts written in words, non-ISO tokens (e.g. USDT), vague timeframes ("first week of May").
- No authentication or multi-user support; single SQLite file. A demo, not a production deployment.
- Tested on Linux (Python 3.13, Node 22). The Windows scripts were checked statically and their steps reproduced on Linux, and setup + tests then passed on a Windows 11 PC (Python 3.10.11, Node 26.15.1).

## Data and privacy

All demo and test data is synthetic: fictional brands and people, `example.com` addresses only.
No real private messages, contact details or credentials are included. Links in emails are never
opened. Error logs record only the error type and route, never email content.

## AI tool disclosure

I designed and directed DealPilot and used **Claude (Anthropic)** as my AI coding assistant to write
most of the code, tests and documentation during the build window. Using a coding agent let one person
ship a tested, full-stack product in 36 hours.

My work:
- Chose the problem and track, and planned the 36-hour build.
- Wrote the security and data rules the project follows (synthetic data only, no secrets in the repo,
  drafts only, treat every email as untrusted, never invent official requirements).
- Directed the build through 18 phases: engine, opportunity scoring, fraud detection, replies,
  dashboard, integration, accuracy work, hardening, judge simulation, Windows deployment and an
  independent audit.
- Made the architecture and scope decisions (Streamlit prototype to FastAPI + React; internal export
  instead of guessing the official Arena format when the starter kit never arrived).
- Reviewed results, and deployed and tested the app on my own Windows 11 PC, where I found and drove
  fixes for real setup issues.

## Reused code disclosure

- No code was copied from other projects or repositories.
- Open-source dependencies are listed in `backend/requirements.txt` and `frontend/package.json`
  (FastAPI, Pydantic, Uvicorn, React, Vite, Tailwind CSS, Vitest, pytest).
- No starter code was provided (the official starter kit was not received).

## More documentation

`docs/DEMO_SCRIPT.md` · `docs/VIDEO_RECORDING_CHECKLIST.md` · `docs/SUBMISSION_CHECKLIST.md` ·
`docs/MASTER_COMPLETION_QUEUE.md` · `docs/JUDGE_SIMULATION_REPORT.md` · `docs/FINAL_HARDENING_REPORT.md` ·
`docs/AUDIT_REPORT.md` · `docs/INTEGRATION_REPORT.md` · `docs/ARENA_VALIDATION_REPORT.md` · `arena/README.md`
