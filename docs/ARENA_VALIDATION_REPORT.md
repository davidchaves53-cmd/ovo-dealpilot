# OVO DealPilot: Arena and AI Validation Report

Date: 2026-12-18 · All numbers below come from commands run in this session.

## 1. Official Arena schema: BLOCKED

- Searched: the web and the developer's local Downloads folder. The OVO starter kit (README, input/output schema,
  labels, example answers, evaluation rules) was **not found**. `arena/official/` is empty.
- Per the rules, the official format was **not invented**. `arena/answers.json` is not generated in an official
  format; the export writes `arena/internal_export.json` (see `arena/README.md`).
- **No official Arena accuracy is claimed.** No official labeled examples or evaluator exist to measure against.

## 2. Real LLM validation: BLOCKED

- No provider configured in the test environment: `DEALPILOT_LLM_PROVIDER`, `OPENAI_API_KEY`,
  `ANTHROPIC_API_KEY` not set; no `.env`; no Ollama on `localhost:11434`. (Checked for presence only.)
- `python evaluate.py --llm` → `BLOCKED: --llm requested but no LLM provider is configured`.
- **No real LLM was tested.** What *is* verified, with simulated providers only (clearly labelled in tests):
  provider selection, grounded-value filtering, rejection of invented facts, JSON parse failures,
  outages falling back to rules (`tests/test_llm.py`, `test_replies.py`, `test_risk.py`).
- To run for real: set the provider and key, then `python evaluate.py --llm --dataset eval/heldout_v2.json`.

## 3. Accuracy measurements (rules engine, synthetic data)

Harness: `backend/evaluate.py` (reproducible; `python evaluate.py --dataset <file>`).
Labeling guide written before any run: `backend/eval/LABELING_GUIDE.md`.
**Data is synthetic and not official.** Labels were written by the same team that built the rules,
so these numbers describe behaviour on fictional emails, not real-world or Arena accuracy.

### Held-out measurements (first run on each set, before any tuning to that set)

| Metric | v1 held-out (30 emails, before fixes) | v2 held-out (16 emails, after fixes) |
|---|---|---|
| Triage accuracy | **77%** (23/30) | **88%** (14/16) |
| Legitimate P / R | 83% / 50% | 83% / 100% |
| Needs review P / R | 45% / 83% | 80% / 100% |
| Suspicious P / R | 100% / 88% | 100% / 80% |
| Spam P / R | 100% / 100% | 100% / 50% |
| Brand extraction | 58% | 100% |
| Budget extraction | 88% | 93% |
| Currency / platforms | 100% / 100% | 100% / 100% |
| Deadline present | 92% | 93% |
| Missing fields left null (no invention) | 15/17 | 13/14 |
| Stated fields found | 44/55 | 28/28 |
| Invalid JSON | 0/30 | 0/16 |

Raw outputs: `eval/results_rules_v1_first_run.json`, `eval/results_rules_v2_first_run.json`.
After fixing the defects found, both sets score 100% triage, but they are then **development sets**,
so those numbers are not accuracy claims (`eval/results_rules_v*_final.json`).

### Defects found by evaluation and fixed
1. Confidence ignored a stated budget + deliverables → real mid-budget offers sent to review.
2. Deliverables missed: Twitch streams, podcast ad reads, carousels.
3. Gifted offers worded "gift you" / "no strings attached" not recognised.
4. Brand phrasings missed ("X here", "X is offering", "We're X").
5. Fee conflicts ("budget $1,200 … the fee would be $2,000") not detected.
6. Overpay-and-wire scam ("wire the rest", "by wire") not detected.
7. "First, purchase … we'll reimburse you" scam not detected.
8. "Video editing services" style spam not detected.

### Extraction gaps seen in results (fixed afterwards, see `test_audit.py`)
- Overpayment emails report the cheque amount as the budget (`v10`, `h21`).
- Budgets in non-ISO tokens (e.g. `4,000 USDT`) aren't parsed (`h19`).
- Vague timeframes ("first week of May") and "confirm today" aren't recognised as deadlines.

## 4. Regression tests (this session, after all fixes)

| Suite | Result |
|---|---|
| Backend `python -m pytest -q` | **206 passed, 0 failed** (incl. later audit + retry tests) |
| Frontend unit `npm test` | **14 passed, 0 failed** |
| Frontend build `npm run build` | clean |
| Browser E2E `pytest e2e` | **1 passed** |
| 12 demo emails | same triage as before the fixes |

(Baseline given in the request was 155 backend tests; it was 168 before this phase. The 2 new tests cover the harness.)

## 5. Remaining blockers

| Blocker | Impact | Unblocked by |
|---|---|---|
| Official starter kit missing | No official `answers.json`, no Arena accuracy | Kit files in `arena/official/` + writing `map_official()` |
| No LLM credentials | LLM paths untested against a real model | Setting a provider key, then `evaluate.py --llm` |
| No official labeled data | Accuracy only on synthetic data | Official examples (harness accepts the same format) |
| Not run on the developer's machine | Windows setup unverified | Running the README commands locally |
