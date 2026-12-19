"""Minimal .env loader (no extra dependency).

Reads KEY=VALUE lines from the repo-root `.env` (then `backend/.env`) into the process
environment. Existing environment variables always win, so values set in the terminal override
the file. Values are never printed or logged.
"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
CANDIDATES = [BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"]


def parse(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if value[:1] in ("'", '"') and value[-1:] == value[:1] and len(value) >= 2:
            value = value[1:-1]
        elif " #" in value:  # inline comment after an unquoted value
            value = value.split(" #", 1)[0].rstrip()
        if key.isidentifier():
            values[key] = value
    return values


def load(paths: list[Path] | None = None) -> list[str]:
    """Load .env files; returns the names (never values) of variables that were set."""
    loaded: list[str] = []
    for path in paths or CANDIDATES:
        if not path.is_file():
            continue
        for key, value in parse(path.read_text(encoding="utf-8-sig")).items():
            if key not in os.environ:
                os.environ[key] = value
                loaded.append(key)
    return loaded
