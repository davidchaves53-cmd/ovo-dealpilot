"""The evaluation harness computes metrics correctly (checked on a tiny hand-made set)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import evaluate  # noqa: E402

SET = [
    {"email_id": "a", "sender": "nina@aurorabottles.example.com", "subject": "Paid partnership",
     "body": ("Hi Sam, I'm Nina from Aurora Bottles. Deliverables: 2 Instagram Reels. Budget: $5,200. "
              "Go-live date: April 12. Usage rights: 30 days.\n\nBest,\nNina Patel"),
     "gold": {"triage": "legitimate_opportunity", "brand_name": "Aurora Bottles", "budget_amount": 5200,
              "currency": "USD", "platforms": ["Instagram"], "has_deadline": True}},
    {"email_id": "b", "sender": None, "subject": None,
     "body": "Grow your followers with our SEO services. Click here. Unsubscribe.",
     "gold": {"triage": "spam"}},
    # deliberately WRONG gold label, to check that errors are counted
    {"email_id": "c", "sender": None, "subject": None,
     "body": "Grow your followers with our SEO services today. Click here.",
     "gold": {"triage": "legitimate_opportunity"}},
]


def test_metrics_are_computed_correctly(monkeypatch, tmp_path):
    monkeypatch.setenv("DEALPILOT_SETTINGS", str(tmp_path / "none.json"))
    r = evaluate.evaluate(SET)
    assert r["dataset_size"] == 3
    assert r["triage_accuracy"] == pytest.approx(2 / 3)
    spam = r["per_class"]["spam"]
    assert spam["precision"] == pytest.approx(0.5) and spam["recall"] == 1.0
    legit = r["per_class"]["legitimate_opportunity"]
    assert legit["precision"] == 1.0 and legit["recall"] == pytest.approx(0.5)
    assert r["extraction_accuracy"]["budget_amount"] == 1.0
    assert r["invalid_json"] == "0/3"
    assert [e["email_id"] for e in r["errors"]] == ["c"]


def test_llm_mode_blocked_without_provider(monkeypatch):
    monkeypatch.delenv("DEALPILOT_LLM_PROVIDER", raising=False)
    with pytest.raises(SystemExit, match="BLOCKED"):
        evaluate.evaluate(SET, use_llm=True)
