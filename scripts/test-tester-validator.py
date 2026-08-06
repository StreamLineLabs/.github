#!/usr/bin/env python3
"""Exercise blocked, invalid-ready, and complete-ready manifest validation."""

from __future__ import annotations

import json
import importlib.util
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate-tester-program.py"
SOURCE_MANIFEST = ROOT / "TESTING" / "release-candidate.json"


def load_validator_module():
    spec = importlib.util.spec_from_file_location("tester_validator", VALIDATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load tester validator module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(manifest: Path, expected: int) -> None:
    result = subprocess.run(
        [sys.executable, str(VALIDATOR), "--manifest", str(manifest)],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    if result.returncode != expected:
        raise AssertionError(
            f"expected validator exit {expected}, got {result.returncode}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


def artifact_items(
    platforms: set[str], version: str, repository: str, workflow: str
) -> list[dict[str, str]]:
    return [
        {
            "platform": platform,
            "url": f"https://example.invalid/{version}/{platform}",
            "sha256": "b" * 64,
            "signature_url": f"https://example.invalid/{version}/{platform}.sig",
            "certificate_url": f"https://example.invalid/{version}/{platform}.pem",
            "provenance_url": (
                f"https://example.invalid/{version}/{platform}.intoto.jsonl"
            ),
            "signature_identity": (
                f"https://github.com/{repository}/.github/workflows/{workflow}"
                f"@refs/tags/v{version}"
            ),
            "oidc_issuer": "https://token.actions.githubusercontent.com",
        }
        for platform in sorted(platforms)
    ]


def main() -> int:
    validator = load_validator_module()
    authorization = validator.github_headers("tester-token")["Authorization"]
    if not authorization.startswith("Bearer ") or not authorization.endswith(
        "tester-token"
    ):
        raise AssertionError("GitHub authorization header is malformed")

    blocked = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    starts_at = now + timedelta(days=1)
    ends_at = starts_at + timedelta(days=7)

    def timestamp(value: datetime) -> str:
        return value.isoformat().replace("+00:00", "Z")

    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)

        blocked_path = directory / "blocked.json"
        blocked_path.write_text(json.dumps(blocked), encoding="utf-8")
        run(blocked_path, 0)

        incomplete = {**blocked, "program_status": "ready"}
        incomplete_path = directory / "incomplete.json"
        incomplete_path.write_text(json.dumps(incomplete), encoding="utf-8")
        run(incomplete_path, 1)

        ready = {
            **blocked,
            "program_status": "ready",
            "channel": "closed-beta",
            "release_candidate": "0.3.0-rc.1",
            "commit_sha": "a" * 40,
            "test_window": {
                "starts_at": timestamp(starts_at),
                "ends_at": timestamp(ends_at),
            },
            "triage": {
                "primary_owner": "@octocat",
                "backup_owner": "@defunkt",
                "initial_response_hours": 8,
            },
            "supported_tracks": ["core-cli", "sdk", "desktop"],
            "supported_sdks": ["python", "go"],
            "smoke_checks": {
                "status": "passed",
                "release_candidate": "0.3.0-rc.1",
                "commit_sha": "a" * 40,
                "completed_at": timestamp(now),
                "evidence_url": (
                    "https://example.invalid/0.3.0-rc.1/smoke-checks"
                ),
            },
            "known_issues_url": "https://example.invalid/known-issues",
            "artifacts": {
                **blocked["artifacts"],
                "core_image": {
                    "status": "published",
                    "reference": "ghcr.io/streamlinelabs/streamline:0.3.0-rc.1",
                    "digest": f"sha256:{'c' * 64}",
                    "signature_identity": (
                        "https://github.com/streamlinelabs/streamline-deploy/"
                        ".github/workflows/docker-publish.yml"
                        "@refs/tags/v0.3.0-rc.1"
                    ),
                    "oidc_issuer": "https://token.actions.githubusercontent.com",
                    "provenance_url": (
                        "https://example.invalid/0.3.0-rc.1/image.intoto.jsonl"
                    ),
                },
                "core_archives": {
                    "status": "published",
                    "items": artifact_items(
                        {
                            "aarch64-apple-darwin",
                            "x86_64-apple-darwin",
                            "aarch64-unknown-linux-gnu",
                            "x86_64-unknown-linux-gnu",
                        },
                        "0.3.0-rc.1",
                        "streamlinelabs/streamline",
                        "release.yml",
                    ),
                },
                "desktop_installers": {
                    "status": "published",
                    "items": artifact_items(
                        {
                            "aarch64-apple-darwin",
                            "x86_64-apple-darwin",
                            "x86_64-unknown-linux-gnu",
                            "x86_64-pc-windows-msvc",
                        },
                        "0.3.0-rc.1",
                        "streamlinelabs/streamline-desktop",
                        "release.yml",
                    ),
                },
                "sdk_packages": {
                    "status": "published",
                    "items": [
                        {
                            "sdk": sdk,
                            "version": "0.3.0-rc.1",
                            "url": f"https://example.invalid/0.3.0-rc.1/{sdk}",
                            "sha256": "d" * 64,
                            "signature_url": (
                                f"https://example.invalid/0.3.0-rc.1/{sdk}.sig"
                            ),
                            "certificate_url": (
                                f"https://example.invalid/0.3.0-rc.1/{sdk}.pem"
                            ),
                            "provenance_url": (
                                f"https://example.invalid/0.3.0-rc.1/{sdk}.intoto.jsonl"
                            ),
                            "signature_identity": (
                                f"https://github.com/streamlinelabs/streamline-{sdk}-sdk/"
                                ".github/workflows/release.yml"
                                "@refs/tags/v0.3.0-rc.1"
                            ),
                            "oidc_issuer": "https://token.actions.githubusercontent.com",
                        }
                        for sdk in ("python", "go")
                    ],
                },
            },
        }
        ready_path = directory / "ready.json"
        ready_path.write_text(json.dumps(ready), encoding="utf-8")
        run(ready_path, 0)

        invalid_window = json.loads(json.dumps(ready))
        invalid_window["test_window"]["ends_at"] = timestamp(now)
        invalid_window_path = directory / "invalid-window.json"
        invalid_window_path.write_text(json.dumps(invalid_window), encoding="utf-8")
        run(invalid_window_path, 1)

        mismatched_release = json.loads(json.dumps(ready))
        mismatched_release["artifacts"]["core_image"]["reference"] = (
            "ghcr.io/streamlinelabs/streamline:0.2.0"
        )
        mismatched_path = directory / "mismatched-release.json"
        mismatched_path.write_text(json.dumps(mismatched_release), encoding="utf-8")
        run(mismatched_path, 1)

        prefix_collision = json.loads(json.dumps(ready))
        prefix_collision["artifacts"]["core_image"]["reference"] = (
            "ghcr.io/streamlinelabs/streamline:0.3.0-rc.10"
        )
        prefix_path = directory / "prefix-collision.json"
        prefix_path.write_text(json.dumps(prefix_collision), encoding="utf-8")
        run(prefix_path, 1)

        suffixed_release = json.loads(json.dumps(ready))
        suffixed_release["artifacts"]["core_image"]["reference"] = (
            "ghcr.io/streamlinelabs/streamline:0.3.0-rc.1-debug"
        )
        suffixed_path = directory / "suffixed-release.json"
        suffixed_path.write_text(json.dumps(suffixed_release), encoding="utf-8")
        run(suffixed_path, 1)

        unknown_track = json.loads(json.dumps(ready))
        unknown_track["supported_tracks"] = ["not-a-track"]
        unknown_track_path = directory / "unknown-track.json"
        unknown_track_path.write_text(json.dumps(unknown_track), encoding="utf-8")
        run(unknown_track_path, 1)

        duplicate_owner = json.loads(json.dumps(ready))
        duplicate_owner["triage"]["backup_owner"] = "@octocat"
        duplicate_owner_path = directory / "duplicate-owner.json"
        duplicate_owner_path.write_text(json.dumps(duplicate_owner), encoding="utf-8")
        run(duplicate_owner_path, 1)

        invalid_owner = json.loads(json.dumps(ready))
        invalid_owner["triage"]["primary_owner"] = "@invalid-"
        invalid_owner_path = directory / "invalid-owner.json"
        invalid_owner_path.write_text(json.dumps(invalid_owner), encoding="utf-8")
        run(invalid_owner_path, 1)

        unknown_sdk = json.loads(json.dumps(ready))
        unknown_sdk["supported_sdks"] = ["fictional"]
        unknown_sdk["artifacts"]["sdk_packages"]["items"][0]["sdk"] = "fictional"
        unknown_sdk_path = directory / "unknown-sdk.json"
        unknown_sdk_path.write_text(json.dumps(unknown_sdk), encoding="utf-8")
        run(unknown_sdk_path, 1)

        duplicate_sdk = json.loads(json.dumps(ready))
        duplicate_sdk["artifacts"]["sdk_packages"]["items"].append(
            json.loads(json.dumps(duplicate_sdk["artifacts"]["sdk_packages"]["items"][0]))
        )
        duplicate_sdk_path = directory / "duplicate-sdk.json"
        duplicate_sdk_path.write_text(json.dumps(duplicate_sdk), encoding="utf-8")
        run(duplicate_sdk_path, 1)

        expired = json.loads(json.dumps(ready))
        expired["test_window"] = {
            "starts_at": timestamp(now - timedelta(days=8)),
            "ends_at": timestamp(now - timedelta(days=1)),
        }
        expired["smoke_checks"]["completed_at"] = timestamp(now - timedelta(days=9))
        expired_path = directory / "expired.json"
        expired_path.write_text(json.dumps(expired), encoding="utf-8")
        run(expired_path, 1)

        future_smoke = json.loads(json.dumps(ready))
        future_smoke["smoke_checks"]["completed_at"] = timestamp(now + timedelta(hours=12))
        future_smoke_path = directory / "future-smoke.json"
        future_smoke_path.write_text(json.dumps(future_smoke), encoding="utf-8")
        run(future_smoke_path, 1)

    print("Tester validator fixture tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
