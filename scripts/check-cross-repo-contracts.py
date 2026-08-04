#!/usr/bin/env python3
"""Verify frozen route/request contracts shared by organization repositories."""

from __future__ import annotations

import re
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]

CHECKS: dict[str, tuple[str, ...]] = {
    "streamline/src/server/api.rs": (
        r'\.route\("/api/v1/topics",',
        r'\.route\("/api/v1/topics/:topic/messages",',
        r'"/api/v1/topics/:topic/partitions/:partition/messages",',
    ),
    "streamline/src/server/http.rs": (
        r'\.route\("/health",',
        r'\.route\("/health/ready",',
        r'\.route\("/info",',
    ),
    "streamline-desktop/src-tauri/src/topic_api.rs": (
        r'format!\("\{\}/api/v1/topics", self\.base_url\)',
        r'"\{\}/\{\}/partitions/\{partition\}/messages\?offset=0&limit=\{limit\}"',
    ),
    "streamline-desktop/src-tauri/src/main.rs": (
        r'format!\("\{\}/health/ready", http_base_url\(config\)\)',
        r'format!\("\{\}/info", http_base_url\(&config\)\)',
    ),
    "streamline-docs/src/pages/streamql.tsx": (
        r'fetch\(`\$\{serverUrl\}/api/v1/query`,',
        r"JSON\.stringify\(\{ sql: query\.trim\(\) \}\)",
    ),
    "homebrew-tap/streamline.rb": (
        r'Kernel\.system\([\s\S]*?http://127\.0\.0\.1:#\{http_port\}/health',
        r'shell_output\("curl -fsS http://127\.0\.0\.1:#\{http_port\}/info"\)',
        r'shell_output\("curl -fsS http://127\.0\.0\.1:#\{http_port\}/api/v1/topics"\)',
    ),
    "streamline-cloud/control-plane/src/main.rs": (
        r'\.route\("/v1/clusters",',
        r'\.route\("/v1/usage",',
    ),
    "streamline-cloud/dashboard/src/App.tsx": (
        r"\$\{API_BASE\}/v1/clusters",
        r"\$\{API_BASE\}/v1/usage",
    ),
}


def main() -> int:
    failures: list[str] = []
    for relative_path, patterns in CHECKS.items():
        path = WORKSPACE / relative_path
        if not path.is_file():
            failures.append(f"missing file: {relative_path}")
            continue
        content = path.read_text(encoding="utf-8")
        for pattern in patterns:
            if re.search(pattern, content) is None:
                failures.append(f"{relative_path}: missing contract pattern {pattern!r}")

    if failures:
        print("Cross-repository contract check failed:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    print(f"Cross-repository contract check passed ({len(CHECKS)} files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
