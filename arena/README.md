# Arena export

**Included in this repo:** `answers.json` (and the same records in `internal_export.json`), generated with
`python export_arena.py --input ../arena/sample_inputs.json --force-answers` from the 12 fictional sample
emails in `sample_inputs.json`. They are in DealPilot's **internal** format (one record per email: triage,
classification, confidence, deal details, opportunity score, risk score and flags, reply draft, review status),
because the official Arena schema was not available during the build.

**Official format: BLOCKED.** The OVO starter kit (README, input/output schema, example answers,
evaluation instructions) was not available during the build, so the official field mapping has
not been written. DealPilot does not guess it, and claims no Arena accuracy.

## What works now
- `cd backend && python export_arena.py` → `arena/internal_export.json` (DealPilot's own format)
- `--input emails.json` analyzes a batch file (internal format: list of `{email_id, sender, subject, body}`), keeping input order
- `--check` validates only: JSON parses, no duplicates, no missing/extra records, input order, required fields
- `--force-answers` also writes `arena/answers.json` **in the internal format** (deadline fallback only; labelled as not official)

## Safety rules (enforced in `backend/arena.py`, tested in `tests/test_arena.py`)
- Records are validated **before** anything is written; on any problem nothing is written and every problem is listed.
- Malformed records, missing/empty/non-string/duplicate IDs, NaN values, missing or extra records and wrong order are errors.
- An official schema that can't be checked (e.g. `jsonschema` not installed) is a **failure**, never a pass.
- An official `answers.json` is only written with a mapper **and** the official schema, and only if the mapped records validate.
- Files are written atomically (temp file + rename), so a crash never leaves a partial export.

## When the kit arrives
1. Copy its files into `arena/official/` (the export command reports what it finds).
2. Read the README and schema; write `map_official()` in `backend/arena.py`, set `OFFICIAL_MAPPER` and `OFFICIAL_ID_FIELD`.
3. Add a loader for the official input file if it differs from the internal format.
4. `pip install jsonschema`, then `python export_arena.py --input <official inputs>`: records are
   validated against the official schema and `arena/answers.json` is written.
5. Compare against the kit's example answers before submitting.
