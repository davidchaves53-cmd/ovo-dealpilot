# AI accuracy audit (Phase 18)

## What the "AI" is
A deterministic rules engine (regex + heuristics) does classification, extraction, risk scoring and
reply templates. An optional LLM layer can refine output; every LLM value must appear verbatim in the
email, otherwise the rules result is kept and the email goes to human review. **The LLM layer has never
run against a real model** (mocked tests only) → F-06.

## Evidence, kept separate
| Dataset | Role | Result | How to quote it |
|---|---|---|---|
| heldout_v1 (30 emails) | First run before any tuning on it | **77%** triage accuracy | "77% on a first-run held-out set of 30 synthetic emails" |
| heldout_v2 (16 emails) | First run before any tuning on it | **88%** | "88% on a second first-run set of 16" |
| Same two sets today | Dev sets (errors were fixed against them) | 100% / 100% | **Do not quote**: it measures fitting, not generalization |
| Official Arena | — | Not available | No official accuracy exists → F-01 |

Labels were written to a pre-registered guide (`backend/eval/LABELING_GUIDE.md`) by the same team that built
the rules, all data is synthetic, and the sets are small (n = 46 total). Expect lower accuracy on real,
messier inboxes.

## Confidence
Heuristic scores, not calibrated probabilities (stated in README).

## Speed (this machine, rules only)
Engine 0.84 ms/email average (p95 1.16 ms); `POST /api/analyze` incl. DB write 5.99 ms average.

## To strengthen the claim
1. Write 30+ new labeled emails without looking at engine output; run once; report that number.
2. Run `evaluate.py --llm` with a real provider; compare with rules-only on the same set.
