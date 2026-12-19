"""Arena export command.

    python export_arena.py                      export stored emails (database)
    python export_arena.py --input emails.json  analyze a batch file (internal input format)
    python export_arena.py --check              validate only, write nothing
    python export_arena.py --force-answers      ALSO write arena/answers.json in the internal
                                                format (deadline fallback; clearly not official)

The official OVO starter-kit format is not available, so by default this writes
arena/internal_export.json and reports that the official mapping is blocked.
Drop the kit's files into arena/official/ and this command reports what it found.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import arena


def main(argv: list[str] | None = None) -> int:
    import envfile
    envfile.load()
    p = argparse.ArgumentParser(description="DealPilot arena export")
    p.add_argument("--input", type=Path, help="JSON list of {email_id, sender?, subject?, body}")
    p.add_argument("--check", action="store_true", help="validate only, write nothing")
    p.add_argument("--force-answers", action="store_true",
                   help="also write arena/answers.json in the INTERNAL format")
    p.add_argument("--out-dir", type=Path, default=arena.ARENA_DIR)
    args = p.parse_args(argv)

    if args.input:
        try:
            emails = arena.load_internal_input(args.input)
        except ValueError as exc:
            print(f"INPUT REJECTED: {exc}")
            return 1
        expected = [str(e["email_id"]) for e in emails]
        records = arena.analyze_batch(emails)
    else:
        import db
        rows = sorted(db.list_analyses(), key=lambda r: r["id"])
        expected = None
        records = [arena.internal_record(r) for r in rows]

    spec = arena.official_spec()
    report = arena.validate(records, expected_ids=expected,
                            required_fields=arena.INTERNAL_REQUIRED_FIELDS,
                            schema_path=spec["schema"] if arena.OFFICIAL_MAPPER else None)
    print(f"Official format: {spec['status']}")
    if spec["files"]:
        print(f"  kit files found: {', '.join(spec['files'])}")
    print(f"Records: {report['records']} | JSON parses: {report['parse_ok']} | "
          f"duplicates: {len(report['duplicates'])} | missing: {len(report['missing'])} | "
          f"extra: {len(report['extra'])} | input order kept: {report['order_ok']}")
    print(f"Schema check: {report['schema']}")
    for problem in report["problems"]:
        print(f"  PROBLEM: {problem}")

    if args.check:
        return 0 if report["ok"] else 1
    try:
        out = arena.write(records, force_answers=args.force_answers, expected_ids=expected,
                          internal_path=args.out_dir / "internal_export.json",
                          answers_path=args.out_dir / "answers.json")
    except arena.ArenaExportError as exc:
        print("EXPORT REFUSED: nothing was written.")
        for problem in exc.report["problems"]:
            print(f"  - {problem}")
        return 1
    for path in out["written"]:
        print(f"Wrote {path}")
    print(out["status"])
    print("No official Arena accuracy is claimed: no evaluation results are available.")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
