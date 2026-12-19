"""OVO Arena export architecture.

STATUS: the official OVO starter kit (README, input schema, output schema, example answers,
evaluation instructions) was NOT available while building. The official field mapping is
therefore BLOCKED and deliberately not invented.

What exists:
- internal_record(): DealPilot's own export record (analysis + human decision).
- validate(): checks that don't depend on the official schema: JSON round-trip, duplicate
  IDs, missing/extra records against an input list, input ordering, required fields.
- official spec detection: put the kit's files in <repo>/arena/official/ and they are found
  automatically. If a JSON Schema file is present and the `jsonschema` package is installed,
  records are validated against it.
- OFFICIAL_MAPPER: None until the kit is read. Implement map_official() and set it.

arena/answers.json is only written once an official mapper exists, or when explicitly forced
(deadline fallback, clearly labelled internal format). No Arena accuracy is claimed anywhere.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable, Iterable, Optional

from core import to_arena_record
from schemas import Analysis

REPO_ROOT = Path(__file__).resolve().parent.parent
ARENA_DIR = REPO_ROOT / "arena"
OFFICIAL_DIR = ARENA_DIR / "official"
INTERNAL_FILE = ARENA_DIR / "internal_export.json"
ANSWERS_FILE = ARENA_DIR / "answers.json"

INTERNAL_REQUIRED_FIELDS = ["email_id", "triage", "classification", "review_status", "reply"]

# Set this to a function (internal record -> official record) once the kit is available,
# and set OFFICIAL_ID_FIELD to the official record-identifier field.
OFFICIAL_MAPPER: Optional[Callable[[dict], dict]] = None
OFFICIAL_ID_FIELD = "email_id"


# ---------------------------------------------------------------------------
# Internal records
# ---------------------------------------------------------------------------

def internal_record(row_or_analysis: dict | Analysis, status: str = "not_reviewed",
                    final_subject: Optional[str] = None,
                    final_body: Optional[str] = None) -> dict:
    """DealPilot's own export record. For a DB row, pass the row dict."""
    if isinstance(row_or_analysis, dict) and "analysis" in row_or_analysis:
        row = row_or_analysis
        a = Analysis.model_validate(row["analysis"])
        status, final_subject, final_body = row["status"], row["final_subject"], row["final_body"]
    else:
        a = row_or_analysis if isinstance(row_or_analysis, Analysis) \
            else Analysis.model_validate(row_or_analysis)
    rec = to_arena_record(a)
    rec["review_status"] = status
    if status == "approved" and final_body:
        rec["reply"] = {"subject": final_subject, "body": final_body, "source": "human_approved"}
    else:
        rec["reply"]["source"] = "suggested_draft"
    return rec


# ---------------------------------------------------------------------------
# Official spec detection
# ---------------------------------------------------------------------------

def official_spec(directory: Optional[Path] = None) -> dict:
    """Describe which official kit files are present. Never guesses their contents."""
    directory = directory or OFFICIAL_DIR
    files = sorted(p.name for p in directory.glob("*")
                   if p.is_file() and not p.name.startswith(".")) if directory.exists() else []
    schema = next((directory / f for f in files if "schema" in f.lower() and f.endswith(".json")), None)
    examples = [directory / f for f in files if "example" in f.lower() or "sample" in f.lower()]
    readme = next((directory / f for f in files if f.lower().startswith("readme")), None)
    if not files:
        status = "blocked: official starter kit not available"
    elif OFFICIAL_MAPPER is None:
        status = "blocked: official kit files found, but the field mapping has not been written yet"
    else:
        status = "official mapping active"
    return {"status": status, "directory": str(directory), "files": files,
            "schema": str(schema) if schema else None, "readme": str(readme) if readme else None,
            "examples": [str(e) for e in examples], "mapping_ready": OFFICIAL_MAPPER is not None}


# ---------------------------------------------------------------------------
# Validation (schema-independent, plus official JSON Schema when present)
# ---------------------------------------------------------------------------

class ArenaExportError(ValueError):
    """Raised when records fail validation; nothing is written."""

    def __init__(self, report: dict):
        self.report = report
        super().__init__("Arena export refused: " + "; ".join(report["problems"][:10]))


MAX_ID_LENGTH = 200


def _id_problem(value) -> Optional[str]:
    if value is None:
        return "missing"
    if not isinstance(value, str):
        return f"not a string ({type(value).__name__})"
    if not value.strip():
        return "empty"
    if value != value.strip():
        return "has leading/trailing spaces"
    if len(value) > MAX_ID_LENGTH:
        return f"longer than {MAX_ID_LENGTH} characters"
    return None


def validate(records: list[dict], expected_ids: Optional[list[str]] = None,
             required_fields: Optional[list[str]] = None, id_field: str = "email_id",
             schema_path: Optional[str] = None) -> dict:
    """Schema-independent checks, plus the official JSON Schema when one is given.
    `ok` is True only if every check that was requested actually ran and passed."""
    problems: list[str] = []
    if not isinstance(records, list):
        problems.append(f"records must be a list, got {type(records).__name__}")
        records = []

    malformed = [i for i, r in enumerate(records) if not isinstance(r, dict)]
    if malformed:
        problems.append(f"malformed records (not JSON objects) at positions {malformed[:10]}")
    objects = [r for r in records if isinstance(r, dict)]

    try:
        reparsed = json.loads(json.dumps(records, ensure_ascii=False, allow_nan=False))
        parse_ok = reparsed == records
        if not parse_ok:
            problems.append("JSON round-trip changed the data")
    except (TypeError, ValueError) as exc:
        parse_ok = False
        problems.append(f"not valid JSON: {exc}")

    ids = [r.get(id_field) for r in objects]
    bad_ids = {}
    for pos, value in enumerate(ids):
        why = _id_problem(value)
        if why:
            bad_ids[pos] = why
    if bad_ids:
        shown = ", ".join(f"#{k}: {v}" for k, v in list(bad_ids.items())[:10])
        problems.append(f"invalid {id_field} in {len(bad_ids)} record(s) ({shown})")
    valid_ids = [i for i in ids if isinstance(i, str)]
    seen, dupes = set(), []
    for i in valid_ids:
        if i in seen and i not in dupes:
            dupes.append(i)
        seen.add(i)
    if dupes:
        problems.append(f"duplicate {id_field}: {dupes[:10]}")

    missing, extra, order_ok = [], [], True
    if expected_ids is not None:
        expected_set = set(expected_ids)
        missing = [i for i in expected_ids if i not in seen]
        extra = [i for i in valid_ids if i not in expected_set]
        order_ok = [i for i in valid_ids if i in expected_set] == [i for i in expected_ids if i in seen]
        if missing:
            problems.append(f"missing records: {missing[:10]}")
        if extra:
            problems.append(f"extra records: {extra[:10]}")
        if not order_ok:
            problems.append("records are not in input order")

    field_gaps = {}
    for pos, r in enumerate(objects):
        gaps = [f for f in (required_fields or []) if f not in r or r[f] is None]
        if gaps:
            field_gaps[str(r.get(id_field, f"#{pos}"))] = gaps
    if field_gaps:
        first = next(iter(field_gaps.items()))
        problems.append(f"missing required fields in {len(field_gaps)} record(s), e.g. {first[0]}: {first[1]}")

    schema_result = "no official schema available"
    if schema_path:
        try:
            import jsonschema  # optional dependency, only needed once the kit arrives
        except ImportError:
            jsonschema = None
            schema_result = "NOT VALIDATED: official schema present but `jsonschema` is not installed"
            problems.append(schema_result + " (pip install jsonschema)")
        if jsonschema is not None:
            try:
                schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
                validator = jsonschema.Draft202012Validator(schema)
                errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(records)]
                schema_result = "valid against official schema" if not errors else f"{len(errors)} schema error(s)"
                problems += errors[:20]
            except (OSError, ValueError, jsonschema.exceptions.SchemaError) as exc:
                schema_result = f"NOT VALIDATED: could not use official schema: {exc}"
                problems.append(schema_result)

    return {"ok": not problems, "records": len(records), "parse_ok": parse_ok,
            "malformed": malformed, "invalid_ids": bad_ids, "duplicates": dupes,
            "missing": missing, "extra": extra, "order_ok": order_ok,
            "field_gaps": field_gaps, "schema": schema_result, "problems": problems}


# ---------------------------------------------------------------------------
# Batch input (internal format) and writing files
# ---------------------------------------------------------------------------

def load_internal_input(path: Path) -> list[dict]:
    """INTERNAL input format: a JSON list of {email_id, sender?, subject?, body}.
    The official input format is unknown; add a loader for it when the kit is available."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"Input is not valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("Input must be a JSON list of email objects")
    errors, seen = [], set()
    for pos, e in enumerate(data):
        if not isinstance(e, dict):
            errors.append(f"#{pos}: not an object")
            continue
        why = _id_problem(e.get("email_id"))
        if why:
            errors.append(f"#{pos}: email_id {why}")
        elif e["email_id"] in seen:
            errors.append(f"#{pos}: duplicate email_id {e['email_id']!r}")
        else:
            seen.add(e["email_id"])
        if not isinstance(e.get("body"), str):
            errors.append(f"#{pos}: body missing or not text")
    if errors:
        raise ValueError("Invalid input file: " + "; ".join(errors[:10]))
    return data


def analyze_batch(emails: Iterable[dict]) -> list[dict]:
    """Analyze emails in input order without touching the database."""
    from core import EmailInputError, analyze
    records = []
    for e in emails:
        try:
            a = analyze(e["body"], sender=e.get("sender"), subject=e.get("subject"),
                        email_id=e["email_id"])
            records.append(internal_record(a))
        except EmailInputError as exc:
            records.append({"email_id": e["email_id"], "error": str(exc),
                            "review_status": "not_reviewed"})
    return records


def _atomic_write(path: Path, data) -> None:
    """Write JSON to a temp file, then rename: never leaves a partial file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def write(records: list[dict], force_answers: bool = False,
          internal_path: Path = INTERNAL_FILE, answers_path: Path = ANSWERS_FILE,
          expected_ids: Optional[list[str]] = None) -> dict:
    """Validate, then write. Raises ArenaExportError (and writes nothing) if validation fails.

    - internal_export.json: written when internal validation passes.
    - answers.json (official): only with an OFFICIAL_MAPPER *and* an official schema, and only if
      the mapped records pass schema validation. No official file is ever written unvalidated.
    - answers.json (forced): internal format, only if internal validation passes; clearly labelled.
    """
    report = validate(records, expected_ids=expected_ids, required_fields=INTERNAL_REQUIRED_FIELDS)
    if not report["ok"]:
        raise ArenaExportError(report)
    spec = official_spec()
    note = spec["status"]
    official = None
    if OFFICIAL_MAPPER is not None:
        if not spec["schema"]:
            raise ArenaExportError({**report, "ok": False, "problems": [
                "official mapper is set but no official schema was found in arena/official/: "
                "refusing to write an unvalidated official answers.json"]})
        official = [OFFICIAL_MAPPER(r) for r in records]
        official_report = validate(official, schema_path=spec["schema"], id_field=OFFICIAL_ID_FIELD)
        if not official_report["ok"]:
            raise ArenaExportError(official_report)
    written = []
    _atomic_write(internal_path, records)
    written.append(str(internal_path))
    if official is not None:
        _atomic_write(answers_path, official)
        written.append(str(answers_path))
        note = "official mapping active; answers.json validated against the official schema"
    elif force_answers:
        _atomic_write(answers_path, records)
        written.append(str(answers_path))
        note += ". WARNING: answers.json was forced in DealPilot's INTERNAL format, not the official format."
    return {"written": written, "status": note, "validation": report}
