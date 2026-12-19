"""Repeatable performance benchmark (in-process; no network; rules only).

    python benchmark.py            -> prints a table, writes eval/benchmark.json

Uses a temporary SQLite file and the fictional emails in seed_data.py + eval/*.json.
Numbers depend on the machine; rerun on yours to compare. Real-LLM latency is not measured
(no provider configured), and would dominate end-to-end time if enabled.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _stats(samples_ms: list[float], errors: int = 0) -> dict:
    s = sorted(samples_ms)
    n = len(s)
    p95 = s[max(0, int(round(0.95 * n)) - 1)] if n else None
    total_s = sum(s) / 1000
    return {"n": n, "avg_ms": round(statistics.mean(s), 3), "median_ms": round(statistics.median(s), 3),
            "p95_ms": round(p95, 3), "max_ms": round(s[-1], 3), "errors": errors,
            "error_rate": round(errors / (n + errors), 4) if n + errors else 0.0,
            "throughput_per_s": round(n / total_s, 1) if total_s else None}


def _time(fn, repeats: int) -> dict:
    samples, errors = [], 0
    for _ in range(repeats):
        t0 = time.perf_counter()
        try:
            fn()
            samples.append((time.perf_counter() - t0) * 1000)
        except Exception:
            errors += 1
    return _stats(samples, errors)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="dealpilot-bench-")
    os.environ["DEALPILOT_DB"] = str(Path(tmp) / "bench.db")
    os.environ["DEALPILOT_SETTINGS"] = str(Path(tmp) / "settings.json")
    os.environ.pop("DEALPILOT_LLM_PROVIDER", None)

    from fastapi.testclient import TestClient

    import arena
    from core import analyze
    from main import app
    from seed_data import SYNTHETIC_EMAILS

    emails = list(SYNTHETIC_EMAILS)
    for f in ("heldout_v1.json", "heldout_v2.json"):
        emails += [{k: e.get(k) for k in ("email_id", "sender", "subject", "body")}
                   for e in json.loads((HERE / "eval" / f).read_text(encoding="utf-8"))]
    results: dict[str, dict] = {}

    # warm-up (imports, regex compilation)
    for e in emails[:5]:
        analyze(e["body"], sender=e["sender"], subject=e["subject"])

    i = iter(range(10**9))
    results["analyze_single_email (engine only)"] = _time(
        lambda: (lambda e: analyze(e["body"], sender=e["sender"], subject=e["subject"]))(
            emails[next(i) % len(emails)]), repeats=1000)

    batch = [dict(e, email_id=f"b{k}") for k, e in enumerate(emails)]
    results[f"batch_of_{len(batch)} (engine only)"] = _time(lambda: arena.analyze_batch(batch), repeats=20)

    client = TestClient(app)
    counter = iter(range(10**9))

    def post_new():
        k = next(counter)
        e = emails[k % len(emails)]
        r = client.post("/api/analyze", json={"body": f"{e['body']}\n\nRef {k}", "sender": e["sender"],
                                              "subject": e["subject"]})
        if r.status_code != 201:
            raise RuntimeError(r.status_code)
    results["POST /api/analyze (incl. DB write + draft)"] = _time(post_new, repeats=300)

    n_records = len(client.get("/api/analyses").json())
    results[f"GET /api/analyses ({n_records} records)"] = _time(lambda: client.get("/api/analyses").raise_for_status(), 50)
    results[f"GET /api/metrics ({n_records} records)"] = _time(lambda: client.get("/api/metrics").raise_for_status(), 50)
    results[f"GET /api/arena/export ({n_records} records)"] = _time(
        lambda: client.get("/api/arena/export").raise_for_status(), 20)
    first = client.get("/api/analyses").json()[-1]["id"]
    results["POST regenerate draft (template)"] = _time(
        lambda: client.post(f"/api/analyses/{first}/drafts", json={"use_llm": False}).raise_for_status(), 100)

    print(f"{'Operation':48s} {'n':>5} {'avg':>8} {'median':>8} {'p95':>8} {'max':>8} {'err%':>5} {'per s':>8}")
    for name, r in results.items():
        print(f"{name:48s} {r['n']:>5} {r['avg_ms']:>7.2f}ms {r['median_ms']:>6.2f}ms {r['p95_ms']:>6.2f}ms "
              f"{r['max_ms']:>6.2f}ms {r['error_rate']*100:>4.1f} {r['throughput_per_s'] or 0:>8.1f}")
    out = HERE / "eval" / "benchmark.json"
    out.write_text(json.dumps({"python": sys.version.split()[0], "platform": sys.platform,
                               "llm": "not configured (rules only)", "results": results}, indent=2),
                   encoding="utf-8")
    print(f"\nSaved {out}. Machine-dependent; LLM latency not included.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
