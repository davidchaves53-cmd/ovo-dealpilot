"""Arena export architecture: blocked-status reporting, validation, batch ordering, file
writing rules. No official format is assumed. All data is fictional."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import arena  # noqa: E402
import export_arena  # noqa: E402
from seed_data import SYNTHETIC_EMAILS  # noqa: E402

BATCH = [{k: e[k] for k in ("email_id", "sender", "subject", "body")} for e in SYNTHETIC_EMAILS[:5]]


# --- official spec detection ----------------------------------------------------

def test_blocked_when_no_kit(tmp_path):
    spec = arena.official_spec(tmp_path / "official")
    assert spec["status"] == "blocked: official starter kit not available"
    assert spec["files"] == [] and spec["mapping_ready"] is False


def test_placeholder_files_are_not_mistaken_for_the_kit(tmp_path):
    d = tmp_path / "official"
    d.mkdir()
    (d / ".gitkeep").write_text("")
    assert arena.official_spec(d)["status"] == "blocked: official starter kit not available"


def test_real_repo_official_dir_reports_kit_missing():
    assert arena.official_spec()["status"] == "blocked: official starter kit not available"


def test_kit_files_detected_but_mapping_still_blocked(tmp_path):
    d = tmp_path / "official"
    d.mkdir()
    (d / "README.md").write_text("kit readme")
    (d / "output_schema.json").write_text("{}")
    (d / "example_answers.json").write_text("[]")
    spec = arena.official_spec(d)
    assert spec["status"].startswith("blocked: official kit files found")
    assert spec["schema"].endswith("output_schema.json")
    assert spec["readme"].endswith("README.md") and len(spec["examples"]) == 1


# --- validation ------------------------------------------------------------------

def test_clean_batch_validates():
    records = arena.analyze_batch(BATCH)
    report = arena.validate(records, expected_ids=[e["email_id"] for e in BATCH],
                            required_fields=arena.INTERNAL_REQUIRED_FIELDS)
    assert report["ok"], report["problems"]
    assert [r["email_id"] for r in records] == [e["email_id"] for e in BATCH]  # input order


def test_detects_missing_extra_duplicates_order_and_fields():
    records = [{"email_id": "b", "triage": "spam", "classification": "spam", "review_status": "x", "reply": {}},
               {"email_id": "a", "triage": "spam", "classification": None, "review_status": "x", "reply": {}},
               {"email_id": "a", "triage": "spam", "classification": "spam", "review_status": "x", "reply": {}},
               {"email_id": "z", "triage": "spam", "classification": "spam", "review_status": "x", "reply": {}}]
    r = arena.validate(records, expected_ids=["a", "b", "c"], required_fields=arena.INTERNAL_REQUIRED_FIELDS)
    assert not r["ok"]
    assert r["duplicates"] == ["a"] and r["missing"] == ["c"] and r["extra"] == ["z"]
    assert r["order_ok"] is False
    assert r["field_gaps"] == {"a": ["classification"]}


def test_detects_unserialisable_records():
    r = arena.validate([{"email_id": "a", "bad": {1, 2}}])
    assert not r["parse_ok"] and not r["ok"]


def test_official_schema_used_when_present(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")  # noqa: F841
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"type": "array", "items": {
        "type": "object", "required": ["email_id", "label"]}}))
    r = arena.validate([{"email_id": "a"}], schema_path=str(schema))
    assert not r["ok"] and "schema error" in r["schema"]


def test_missing_schema_package_is_a_failure_not_a_pass(tmp_path, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "jsonschema":
            raise ImportError
        return real_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    r = arena.validate([{"email_id": "a"}], schema_path=str(schema))
    assert r["ok"] is False
    assert r["schema"].startswith("NOT VALIDATED") and "jsonschema" in r["problems"][-1]


# --- batch input -------------------------------------------------------------------

def test_bad_input_file_rejected(tmp_path):
    f = tmp_path / "in.json"
    f.write_text(json.dumps([{"body": "no id"}]))
    with pytest.raises(ValueError):
        arena.load_internal_input(f)


def test_empty_email_in_batch_is_reported_not_dropped():
    records = arena.analyze_batch([{"email_id": "e1", "body": "  "}, BATCH[0]])
    assert [r["email_id"] for r in records] == ["e1", BATCH[0]["email_id"]]
    assert "error" in records[0]


# --- writing rules -------------------------------------------------------------------

def test_cli_batch_writes_internal_only_by_default(tmp_path):
    inp = tmp_path / "emails.json"
    inp.write_text(json.dumps(BATCH))
    out = tmp_path / "arena"
    assert export_arena.main(["--input", str(inp), "--out-dir", str(out)]) == 0
    data = json.loads((out / "internal_export.json").read_text(encoding="utf-8"))
    assert [r["email_id"] for r in data] == [e["email_id"] for e in BATCH]
    assert not (out / "answers.json").exists()


def test_force_answers_is_explicit_and_labelled(tmp_path, capsys):
    inp = tmp_path / "emails.json"
    inp.write_text(json.dumps(BATCH))
    out = tmp_path / "arena"
    export_arena.main(["--input", str(inp), "--out-dir", str(out), "--force-answers"])
    assert (out / "answers.json").exists()
    printed = capsys.readouterr().out
    assert "INTERNAL format, not the official format" in printed
    assert "No official Arena accuracy is claimed" in printed


def test_check_mode_writes_nothing(tmp_path):
    inp = tmp_path / "emails.json"
    inp.write_text(json.dumps(BATCH))
    out = tmp_path / "arena"
    assert export_arena.main(["--input", str(inp), "--out-dir", str(out), "--check"]) == 0
    assert not out.exists()


def test_official_mapper_without_schema_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(arena, "OFFICIAL_MAPPER", lambda r: {"id": r["email_id"]})
    monkeypatch.setattr(arena, "OFFICIAL_DIR", tmp_path / "official")
    records = arena.analyze_batch(BATCH[:2])
    with pytest.raises(arena.ArenaExportError, match="no official schema"):
        arena.write(records, internal_path=tmp_path / "i.json", answers_path=tmp_path / "answers.json")
    assert not (tmp_path / "answers.json").exists() and not (tmp_path / "i.json").exists()


def test_official_mapper_with_schema_writes_only_valid_output(tmp_path, monkeypatch):
    pytest.importorskip("jsonschema")
    official = tmp_path / "official"
    official.mkdir()
    (official / "output_schema.json").write_text(json.dumps({"type": "array", "items": {
        "type": "object", "required": ["id", "label"], "properties": {"label": {"enum": ["a", "b"]}}}}))
    monkeypatch.setattr(arena, "OFFICIAL_DIR", official)
    monkeypatch.setattr(arena, "OFFICIAL_ID_FIELD", "id")
    records = arena.analyze_batch(BATCH[:2])

    monkeypatch.setattr(arena, "OFFICIAL_MAPPER", lambda r: {"id": r["email_id"], "label": "a"})
    out = arena.write(records, internal_path=tmp_path / "i.json", answers_path=tmp_path / "answers.json")
    assert json.loads((tmp_path / "answers.json").read_text())[0] == {"id": records[0]["email_id"], "label": "a"}
    assert "validated against the official schema" in out["status"]

    (tmp_path / "answers.json").unlink()
    monkeypatch.setattr(arena, "OFFICIAL_MAPPER", lambda r: {"id": r["email_id"], "label": "WRONG"})
    with pytest.raises(arena.ArenaExportError):
        arena.write(records, internal_path=tmp_path / "i2.json", answers_path=tmp_path / "answers.json")
    assert not (tmp_path / "answers.json").exists()


# --- regression tests for the export-reliability fixes ---------------------------------

def test_malformed_records_reported_not_crashing():
    r = arena.validate([{"email_id": "a"}, "not an object", 42, None])
    assert r["ok"] is False and r["malformed"] == [1, 2, 3]


@pytest.mark.parametrize("bad_id,why", [(None, "missing"), (7, "not a string"), ("", "empty"),
                                        ("  a", "spaces"), ("x" * 201, "longer")])
def test_invalid_ids_reported(bad_id, why):
    r = arena.validate([{"email_id": bad_id}])
    assert r["ok"] is False and why in r["invalid_ids"][0]


def test_nan_values_rejected():
    r = arena.validate([{"email_id": "a", "score": float("nan")}])
    assert r["ok"] is False and not r["parse_ok"]


def test_write_refuses_invalid_records_and_writes_nothing(tmp_path):
    good = arena.analyze_batch(BATCH[:2])
    bad = good + [dict(good[0])]  # duplicate id
    with pytest.raises(arena.ArenaExportError, match="duplicate"):
        arena.write(bad, internal_path=tmp_path / "i.json", answers_path=tmp_path / "a.json")
    assert list(tmp_path.iterdir()) == []


def test_force_answers_also_requires_valid_records(tmp_path):
    records = arena.analyze_batch([{"email_id": "e1", "body": "  "}])  # error record, missing fields
    with pytest.raises(arena.ArenaExportError, match="missing required fields"):
        arena.write(records, force_answers=True, internal_path=tmp_path / "i.json",
                    answers_path=tmp_path / "answers.json")
    assert not (tmp_path / "answers.json").exists()


def test_write_checks_completeness_against_input(tmp_path):
    records = arena.analyze_batch(BATCH[:2])
    with pytest.raises(arena.ArenaExportError, match="missing records"):
        arena.write(records, expected_ids=[e["email_id"] for e in BATCH[:3]],
                    internal_path=tmp_path / "i.json", answers_path=tmp_path / "a.json")


def test_write_is_atomic(tmp_path, monkeypatch):
    records = arena.analyze_batch(BATCH[:2])
    target = tmp_path / "i.json"
    target.write_text("[\"previous good export\"]")
    real_dumps = json.dumps

    def failing_dumps(obj, *a, **k):
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            raise OSError("disk full (simulated)")
        return real_dumps(obj, *a, **k)
    monkeypatch.setattr(arena.json, "dumps", failing_dumps)
    with pytest.raises(OSError):
        arena._atomic_write(target, records)
    assert target.read_text() == "[\"previous good export\"]"  # untouched
    assert not (tmp_path / "i.json.tmp").exists()


def test_order_preserved_through_write(tmp_path):
    shuffled = [BATCH[3], BATCH[0], BATCH[4], BATCH[1]]
    records = arena.analyze_batch(shuffled)
    arena.write(records, expected_ids=[e["email_id"] for e in shuffled],
                internal_path=tmp_path / "i.json", answers_path=tmp_path / "a.json")
    assert [r["email_id"] for r in json.loads((tmp_path / "i.json").read_text())] == \
        [e["email_id"] for e in shuffled]


@pytest.mark.parametrize("content,msg", [
    ("not json", "not valid JSON"), ('{"a": 1}', "JSON list"),
    ('[{"email_id": "a", "body": "x"}, {"email_id": "a", "body": "y"}]', "duplicate email_id"),
    ('[{"email_id": 5, "body": "x"}]', "not a string"), ('[{"email_id": "a"}]', "body missing"),
    ('["just text"]', "not an object"),
])
def test_input_file_errors_are_clear(tmp_path, content, msg):
    f = tmp_path / "in.json"
    f.write_text(content)
    with pytest.raises(ValueError, match=msg):
        arena.load_internal_input(f)


def test_cli_refuses_bad_input_and_writes_nothing(tmp_path, capsys):
    f = tmp_path / "in.json"
    f.write_text('[{"email_id": "a", "body": "x"}, {"email_id": "a", "body": "y"}]')
    out = tmp_path / "arena"
    assert export_arena.main(["--input", str(f), "--out-dir", str(out)]) == 1
    assert "INPUT REJECTED" in capsys.readouterr().out and not out.exists()
