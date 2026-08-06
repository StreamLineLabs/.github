#!/usr/bin/env python3
"""Expose the execution report form only while tester execution is ready."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "TESTING" / "release-candidate.json"
SOURCE = ROOT / "TESTING" / "forms" / "release_candidate_test.yml"
ACTIVE = ROOT / ".github" / "ISSUE_TEMPLATE" / "release_candidate_test.yml"


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("program_status") == "ready":
        ACTIVE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE, ACTIVE)
        print(f"Published tester report form: {ACTIVE}")
    else:
        ACTIVE.unlink(missing_ok=True)
        print(f"Tester report form hidden for status {manifest.get('program_status')!r}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
