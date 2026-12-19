"""Reproducible evaluation harness for DealPilot.

    python evaluate.py                                   rules only, eval/heldout_v1.json
    python evaluate.py --dataset path.json --llm         use the configured LLM provider
    python evaluate.py --out eval/results.json

Dataset format: list of {email_id, sender, subject, body, gold: {triage, brand_name?,
budget_amount?, currency?, platforms?, has_deadline?}}. Emails without extraction gold
(e.g. spam) are scored on triage only.

The default dataset is SYNTHETIC and NOT official OVO data: numbers measure behaviour on
fictional emails, not real-world or Arena accuracy. Use official labeled examples when the
starter kit provides them (same format, or add a loader).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

LABELS = ["legitimate_opportunity", "uncertain_needs_review", "suspicious_possible_scam", "spam"]
EXTRACT_FIELDS = ["brand_name", "budget_amount", "currency", "platforms", "has_deadline"]


def _norm_brand(v):
    return v.strip().lower() if isinstance(v, str) else v


def predicted_fields(a) -> dict:
    d = a.deal
    return {
        "brand_name": d.brand_name if d.brand_source == "email_text" else None,
        "budget_amount": d.budget_amount,
        "currency": d.currency,
        "platforms": sorted(d.platforms),
        "has_deadline": bool(d.deadlines),
    }


def field_match(name: str, pred, gold) -> bool:
    if name == "brand_name":
        return _norm_brand(pred) == _norm_brand(gold)
    if name == "budget_amount":
        return (pred is None and gold is None) or (
            pred is not None and gold is not None and abs(float(pred) - float(gold)) < 0.01)
    if name == "platforms":
        return sorted(pred or []) == sorted(gold or [])
    return pred == gold


def evaluate(dataset: list[dict], use_llm: bool = False) -> dict:
    from core import analyze
    from schemas import Analysis
    import llm
    import scoring

    completer = llm.get_completer() if use_llm else None
    if use_llm and completer is None:
        raise SystemExit("BLOCKED: --llm requested but no LLM provider is configured "
                         "(set DEALPILOT_LLM_PROVIDER and its API key).")
    config = scoring.ScoringConfig()  # defaults, so results don't depend on local settings

    rows, confusion = [], Counter()
    invalid_json = llm_failures = llm_calls = reply_ok = 0
    field_hits = Counter(); field_total = Counter()
    null_gold = null_kept = present_gold = present_found = 0
    started = time.perf_counter()

    for item in dataset:
        gold = item["gold"]
        a = analyze(item["body"], sender=item.get("sender"), subject=item.get("subject"),
                    email_id=item["email_id"], completer=completer, config=config)
        # "invalid JSON": the full analysis must serialise and re-validate cleanly
        try:
            Analysis.model_validate(json.loads(a.model_dump_json()))
        except Exception:
            invalid_json += 1
        llm_calls += a.llm_calls
        if "unavailable" in a.llm_status or "rejected" in a.llm_status:
            llm_failures += 1

        reply_checks = [q for q in a.quality_checks
                        if q.check in ("reply_claims_supported", "reply_appropriate")]
        reply_ok += all(q.passed for q in reply_checks)
        confusion[(gold["triage"], a.triage.value)] += 1
        row = {"email_id": item["email_id"], "gold": gold["triage"], "pred": a.triage.value,
               "correct": gold["triage"] == a.triage.value, "field_errors": {}}

        if any(f in gold for f in EXTRACT_FIELDS):
            pred = predicted_fields(a)
            for f in EXTRACT_FIELDS:
                if f not in gold:
                    continue
                field_total[f] += 1
                ok = field_match(f, pred[f], gold[f])
                field_hits[f] += ok
                if not ok:
                    row["field_errors"][f] = {"gold": gold[f], "pred": pred[f]}
                if f in ("brand_name", "budget_amount", "currency"):
                    if gold[f] is None:
                        null_gold += 1
                        null_kept += pred[f] is None
                    else:
                        present_gold += 1
                        present_found += pred[f] is not None
        rows.append(row)

    n = len(dataset)
    correct = sum(r["correct"] for r in rows)
    per_class = {}
    for label in LABELS:
        tp = confusion[(label, label)]
        fp = sum(v for (g, p), v in confusion.items() if p == label and g != label)
        fn = sum(v for (g, p), v in confusion.items() if g == label and p != label)
        support = sum(v for (g, _), v in confusion.items() if g == label)
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = (2 * precision * recall / (precision + recall)
              if precision and recall else (0.0 if support else None))
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1, "support": support}

    return {
        "dataset_size": n,
        "mode": "llm" if use_llm else "rules_only",
        "triage_accuracy": correct / n if n else None,
        "per_class": per_class,
        "confusion": {f"{g} -> {p}": v for (g, p), v in sorted(confusion.items())},
        "extraction_accuracy": {f: field_hits[f] / field_total[f] for f in field_total},
        "missing_field_handling": {
            "gold_null_left_null": f"{null_kept}/{null_gold}",
            "gold_present_found": f"{present_found}/{present_gold}",
        },
        "invalid_json": f"{invalid_json}/{n}",
        "reply_validation_pass": f"{reply_ok}/{n}",
        "llm_calls": llm_calls,
        "llm_failures_or_rejections": llm_failures,
        "seconds": round(time.perf_counter() - started, 3),
        "errors": [r for r in rows if not r["correct"] or r["field_errors"]],
    }


def main(argv: list[str] | None = None) -> int:
    import envfile
    envfile.load()
    p = argparse.ArgumentParser(description="DealPilot evaluation harness")
    p.add_argument("--dataset", type=Path, default=Path(__file__).parent / "eval" / "heldout_v1.json")
    p.add_argument("--llm", action="store_true", help="use the configured LLM provider")
    p.add_argument("--out", type=Path, help="write the full JSON report here")
    args = p.parse_args(argv)
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    report = evaluate(dataset, use_llm=args.llm)

    pct = lambda v: "n/a" if v is None else f"{v:.0%}"  # noqa: E731
    print(f"Dataset: {args.dataset.name} ({report['dataset_size']} emails) | mode: {report['mode']}")
    print(f"Triage accuracy: {pct(report['triage_accuracy'])}")
    for label, m in report["per_class"].items():
        print(f"  {label:26s} P {pct(m['precision']):>4}  R {pct(m['recall']):>4}  "
              f"F1 {pct(m['f1']):>4}  n={m['support']}")
    print("Extraction accuracy: " + ", ".join(f"{k} {pct(v)}" for k, v in report["extraction_accuracy"].items()))
    print(f"Missing-field handling: null kept {report['missing_field_handling']['gold_null_left_null']}, "
          f"present found {report['missing_field_handling']['gold_present_found']}")
    print(f"Reply validation pass: {report['reply_validation_pass']}")
    print(f"Invalid JSON: {report['invalid_json']} | LLM calls: {report['llm_calls']} | "
          f"LLM failures/rejections: {report['llm_failures_or_rejections']}")
    print(f"Errors: {len(report['errors'])} emails with a wrong label or field")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Full report: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
