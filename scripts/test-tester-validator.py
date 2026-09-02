#!/usr/bin/env python3
"""Exercise blocked, invalid-ready, and complete-ready manifest validation."""

from __future__ import annotations

import argparse
import json
import importlib.util
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate-tester-program.py"
SOURCE_MANIFEST = ROOT / "TESTING" / "release-candidate.json"

TERRAFORM_VERSION = "0.3.0-rc.1"
TERRAFORM_CLI_VERSION = "1.7.5"
SETUP_TERRAFORM_ACTION = (
    "hashicorp/setup-terraform@b9cd54a3c349d3f38e8881555d616ced269862dd"
)
TERRAFORM_PLATFORMS = (
    "darwin_amd64",
    "darwin_arm64",
    "linux_amd64",
    "linux_arm64",
    "windows_amd64",
)



def load_validator_module():
    spec = importlib.util.spec_from_file_location("tester_validator", VALIDATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load tester validator module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(manifest: Path, expected: int, expect: str | None = None) -> None:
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
    # A negative fixture that fails for an unrelated reason silently stops
    # testing the rule it was written for, so assert the diagnostic too.
    if expect is not None and expect not in (result.stdout + result.stderr):
        raise AssertionError(
            f"{manifest.name}: expected a failure mentioning {expect!r}\n"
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


def terraform_provider_entry(version: str) -> dict[str, object]:
    """A fully published terraform_provider manifest entry for fixtures."""
    base = f"https://example.invalid/v{version}"
    return {
        "status": "published",
        "reference": "registry.terraform.io/streamlinelabs/streamline",
        "version": version,
        "checksum_manifest_url": (
            f"{base}/terraform-provider-streamline_{version}_SHA256SUMS"
        ),
        "checksum_manifest_sha256": "f" * 64,
        "signature_url": (
            f"{base}/terraform-provider-streamline_{version}_SHA256SUMS.sig"
        ),
        "certificate_url": (
            f"{base}/terraform-provider-streamline_{version}_SHA256SUMS.pem"
        ),
        "provenance_url": f"{base}/terraform-provider-streamline_{version}.intoto.jsonl",
        "signature_identity": (
            "https://github.com/streamlinelabs/terraform-provider-streamline/"
            f".github/workflows/release.yml@refs/tags/v{version}"
        ),
        "oidc_issuer": "https://token.actions.githubusercontent.com",
        "packages": [
            {
                "platform": platform,
                "url": (
                    f"{base}/terraform-provider-streamline_{version}_{platform}.zip"
                ),
                "sha256": "b" * 64,
            }
            for platform in TERRAFORM_PLATFORMS
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--terraform-init-fixture",
        action="store_true",
        help="Run the generated provider mirror through the installed Terraform CLI",
    )
    args = parser.parse_args(argv)
    if args.terraform_init_fixture:
        verify_real_terraform_init_fixture()
        print("Real Terraform offline-init fixture passed.")
        return 0

    validator = load_validator_module()
    authorization = validator.github_headers("tester-token")["Authorization"]
    if not authorization.startswith("Bearer ") or not authorization.endswith(
        "tester-token"
    ):
        raise AssertionError("GitHub authorization header is malformed")
    team_accept = validator.github_headers(
        "tester-token", "application/vnd.github.v3.repository+json"
    )["Accept"]
    if team_accept != "application/vnd.github.v3.repository+json":
        raise AssertionError("GitHub Accept header override is not honoured")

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

        # A blocked manifest must stay honest: it may not claim published
        # artifacts, passing smoke checks, open tracks, or omit its blockers.
        no_blockers = json.loads(json.dumps(blocked))
        no_blockers["known_blockers"] = []
        no_blockers_path = directory / "blocked-no-blockers.json"
        no_blockers_path.write_text(json.dumps(no_blockers), encoding="utf-8")
        run(no_blockers_path, 1)

        blank_blocker = json.loads(json.dumps(blocked))
        blank_blocker["known_blockers"] = ["   "]
        blank_blocker_path = directory / "blocked-blank-blocker.json"
        blank_blocker_path.write_text(json.dumps(blank_blocker), encoding="utf-8")
        run(blank_blocker_path, 1)

        blocked_published = json.loads(json.dumps(blocked))
        blocked_published["artifacts"]["core_image"]["status"] = "published"
        blocked_published_path = directory / "blocked-published.json"
        blocked_published_path.write_text(
            json.dumps(blocked_published), encoding="utf-8"
        )
        run(blocked_published_path, 1)

        blocked_items = json.loads(json.dumps(blocked))
        blocked_items["artifacts"]["core_archives"]["items"] = [
            {"platform": "x86_64-unknown-linux-gnu"}
        ]
        blocked_items_path = directory / "blocked-items.json"
        blocked_items_path.write_text(json.dumps(blocked_items), encoding="utf-8")
        run(blocked_items_path, 1)

        blocked_smoke = json.loads(json.dumps(blocked))
        blocked_smoke["smoke_checks"]["status"] = "passed"
        blocked_smoke_path = directory / "blocked-smoke.json"
        blocked_smoke_path.write_text(json.dumps(blocked_smoke), encoding="utf-8")
        run(blocked_smoke_path, 1)

        blocked_tracks = json.loads(json.dumps(blocked))
        blocked_tracks["supported_tracks"] = ["core-cli"]
        blocked_tracks_path = directory / "blocked-tracks.json"
        blocked_tracks_path.write_text(json.dumps(blocked_tracks), encoding="utf-8")
        run(blocked_tracks_path, 1)

        blocked_sdks = json.loads(json.dumps(blocked))
        blocked_sdks["supported_sdks"] = ["python"]
        blocked_sdks_path = directory / "blocked-sdks.json"
        blocked_sdks_path.write_text(json.dumps(blocked_sdks), encoding="utf-8")
        run(blocked_sdks_path, 1)

        blocked_rc = json.loads(json.dumps(blocked))
        blocked_rc["release_candidate"] = "0.3.0"
        blocked_rc_path = directory / "blocked-release-candidate.json"
        blocked_rc_path.write_text(json.dumps(blocked_rc), encoding="utf-8")
        run(blocked_rc_path, 1)

        blocked_sha = json.loads(json.dumps(blocked))
        blocked_sha["commit_sha"] = "abc123"
        blocked_sha_path = directory / "blocked-commit-sha.json"
        blocked_sha_path.write_text(json.dumps(blocked_sha), encoding="utf-8")
        run(blocked_sha_path, 1)

        blocked_channel = json.loads(json.dumps(blocked))
        blocked_channel["channel"] = ""
        blocked_channel_path = directory / "blocked-channel.json"
        blocked_channel_path.write_text(json.dumps(blocked_channel), encoding="utf-8")
        run(blocked_channel_path, 1)

        unknown_status = json.loads(json.dumps(blocked))
        unknown_status["program_status"] = "in-progress"
        unknown_status_path = directory / "unknown-status.json"
        unknown_status_path.write_text(json.dumps(unknown_status), encoding="utf-8")
        run(unknown_status_path, 1)

        malformed_path = directory / "malformed.json"
        malformed_path.write_text("{not json", encoding="utf-8")
        run(malformed_path, 1)

        missing_path = directory / "does-not-exist.json"
        run(missing_path, 1)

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

        stray_sdks = json.loads(json.dumps(ready))
        stray_sdks["supported_tracks"] = ["core-cli"]
        stray_sdks_path = directory / "stray-sdks.json"
        stray_sdks_path.write_text(json.dumps(stray_sdks), encoding="utf-8")
        run(stray_sdks_path, 1)

        invalid_artifact_status = json.loads(json.dumps(ready))
        invalid_artifact_status["artifacts"]["kubernetes_bundle"]["status"] = "soon"
        invalid_artifact_status_path = directory / "invalid-artifact-status.json"
        invalid_artifact_status_path.write_text(
            json.dumps(invalid_artifact_status), encoding="utf-8"
        )
        run(invalid_artifact_status_path, 1)

        blank_channel = json.loads(json.dumps(ready))
        blank_channel["channel"] = None
        blank_channel_path = directory / "ready-blank-channel.json"
        blank_channel_path.write_text(json.dumps(blank_channel), encoding="utf-8")
        run(blank_channel_path, 1)

        insecure_url = json.loads(json.dumps(ready))
        insecure_url["artifacts"]["core_archives"]["items"][0]["url"] = (
            "http://example.invalid/0.3.0-rc.1/aarch64-apple-darwin"
        )
        insecure_url_path = directory / "insecure-url.json"
        insecure_url_path.write_text(json.dumps(insecure_url), encoding="utf-8")
        run(insecure_url_path, 1)

        # ------------------------------------------------------------------
        # Terraform track: the declared package set must be complete and
        # self-consistent, because the artifact verifier resolves each package
        # URL against the signed checksum manifest.
        # ------------------------------------------------------------------
        terraform = json.loads(json.dumps(ready))
        terraform["supported_tracks"] = ["terraform"]
        terraform.pop("supported_sdks", None)
        terraform["supported_sdks"] = []
        terraform["artifacts"]["terraform_provider"] = terraform_provider_entry(
            "0.3.0-rc.1"
        )
        terraform["artifacts"]["cloud_environment"] = {
            "status": "published",
            "environment_reference": "streamline-cloud/rc-0.3.0-rc.1",
            "instructions_url": "https://example.invalid/0.3.0-rc.1/cloud",
        }
        terraform_path = directory / "terraform-ready.json"
        terraform_path.write_text(json.dumps(terraform), encoding="utf-8")
        run(terraform_path, 0)

        terraform_cases: list[tuple[str, object, str]] = [
            # A signed checksum manifest with no declared packages proves
            # nothing is installable.
            ("no-packages", [], "must declare the provider archives"),
            ("packages-not-a-list", {}, "packages must be a list"),
        ]
        for label, packages, expect in terraform_cases:
            broken = json.loads(json.dumps(terraform))
            broken["artifacts"]["terraform_provider"]["packages"] = packages
            path = directory / f"terraform-{label}.json"
            path.write_text(json.dumps(broken), encoding="utf-8")
            run(path, 1, expect)

        # Missing a required platform: testers on that platform cannot run the
        # track at all.
        missing_platform = json.loads(json.dumps(terraform))
        missing_platform["artifacts"]["terraform_provider"]["packages"] = [
            package
            for package in terraform["artifacts"]["terraform_provider"]["packages"]
            if package["platform"] != "windows_amd64"
        ]
        missing_platform_path = directory / "terraform-missing-platform.json"
        missing_platform_path.write_text(
            json.dumps(missing_platform), encoding="utf-8"
        )
        run(missing_platform_path, 1, "missing required platforms")

        # An archive built for a different version is signed, hashes correctly,
        # and installs the wrong provider — the exact case that must fail.
        opposite_version = json.loads(json.dumps(terraform))
        opposite_version["artifacts"]["terraform_provider"]["packages"][0]["url"] = (
            "https://example.invalid/v0.3.0-rc.1/"
            "terraform-provider-streamline_0.2.0_darwin_amd64.zip"
        )
        opposite_version_path = directory / "terraform-opposite-version.json"
        opposite_version_path.write_text(
            json.dumps(opposite_version), encoding="utf-8"
        )
        run(opposite_version_path, 1, "declares version")

        # The declared platform must agree with the archive filename.
        platform_mismatch = json.loads(json.dumps(terraform))
        platform_mismatch["artifacts"]["terraform_provider"]["packages"][0][
            "platform"
        ] = "linux_arm64"
        platform_mismatch_path = directory / "terraform-platform-mismatch.json"
        platform_mismatch_path.write_text(
            json.dumps(platform_mismatch), encoding="utf-8"
        )
        run(platform_mismatch_path, 1, "but the archive name says")

        # A URL that is not a provider archive at all.
        wrong_name = json.loads(json.dumps(terraform))
        wrong_name["artifacts"]["terraform_provider"]["packages"][0]["url"] = (
            "https://example.invalid/v0.3.0-rc.1/provider.tar.gz"
        )
        wrong_name_path = directory / "terraform-wrong-name.json"
        wrong_name_path.write_text(json.dumps(wrong_name), encoding="utf-8")
        run(wrong_name_path, 1, "_<version>_<os>_<arch>.zip")

        # Plain HTTP, a malformed digest, and a duplicated platform.
        insecure_package = json.loads(json.dumps(terraform))
        insecure_package["artifacts"]["terraform_provider"]["packages"][0]["url"] = (
            "http://example.invalid/v0.3.0-rc.1/"
            "terraform-provider-streamline_0.3.0-rc.1_darwin_amd64.zip"
        )
        insecure_package_path = directory / "terraform-insecure-package.json"
        insecure_package_path.write_text(
            json.dumps(insecure_package), encoding="utf-8"
        )
        run(insecure_package_path, 1, "must be an HTTPS URL")

        bad_digest = json.loads(json.dumps(terraform))
        bad_digest["artifacts"]["terraform_provider"]["packages"][0]["sha256"] = "abc"
        bad_digest_path = directory / "terraform-bad-digest.json"
        bad_digest_path.write_text(json.dumps(bad_digest), encoding="utf-8")
        run(bad_digest_path, 1, "must be a lowercase SHA-256 digest")

        duplicate_platform = json.loads(json.dumps(terraform))
        packages = duplicate_platform["artifacts"]["terraform_provider"]["packages"]
        packages.append(json.loads(json.dumps(packages[0])))
        duplicate_platform_path = directory / "terraform-duplicate-platform.json"
        duplicate_platform_path.write_text(
            json.dumps(duplicate_platform), encoding="utf-8"
        )
        run(duplicate_platform_path, 1, "is declared more than once")

        bad_reference = json.loads(json.dumps(terraform))
        bad_reference["artifacts"]["terraform_provider"]["reference"] = "streamline"
        bad_reference_path = directory / "terraform-bad-reference.json"
        bad_reference_path.write_text(json.dumps(bad_reference), encoding="utf-8")
        run(bad_reference_path, 1, "<hostname>/<namespace>/<type>")

        # A blocked manifest must not advertise provider packages either.
        blocked_packages = json.loads(json.dumps(blocked))
        blocked_packages["artifacts"]["terraform_provider"]["packages"] = [
            {"platform": "linux_amd64", "url": "https://example.invalid/a.zip"}
        ]
        blocked_packages_path = directory / "blocked-terraform-packages.json"
        blocked_packages_path.write_text(
            json.dumps(blocked_packages), encoding="utf-8"
        )
        run(blocked_packages_path, 1, "packages must be empty while program_status is blocked")

    verify_org_contracts_terraform_setup()
    verify_installer_gate_wiring()
    verify_artifact_guards()
    verify_terraform_package_guards()

    print("Tester validator fixture tests passed.")
    return 0


# ---------------------------------------------------------------------------
# Terraform provider package verification
# ---------------------------------------------------------------------------


def load_verifier():
    spec = importlib.util.spec_from_file_location(
        "tester_artifacts", ROOT / "scripts" / "verify-tester-artifacts.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load tester artifact verifier module")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    return verifier


def build_provider_zip(
    path: Path,
    version: str,
    platform: str,
    *,
    executable_name: str | None = None,
    extra_members: tuple[str, ...] = (),
    mode: int = 0o755,
    payload: bytes = b"\x7fELF fake terraform provider",
) -> None:
    """Write a zip shaped like a real goreleaser provider archive."""
    goos = platform.split("_", 1)[0]
    if executable_name is None:
        executable_name = f"terraform-provider-streamline_v{version}"
        if goos == "windows":
            executable_name += ".exe"
    with zipfile.ZipFile(path, "w") as bundle:
        info = zipfile.ZipInfo(executable_name)
        info.external_attr = (mode & 0xFFFF) << 16
        bundle.writestr(info, payload)
        for member in extra_members:
            bundle.writestr(member, b"member\n")


def write_checksums(path: Path, archives: dict[str, Path]) -> None:
    """Write a SHA256SUMS file in `sha256sum` format for the given archives."""
    lines = []
    for name in sorted(archives):
        digest = hashlib_sha256(archives[name])
        lines.append(f"{digest}  {name}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def hashlib_sha256(path: Path) -> str:
    import hashlib

    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def make_release(
    directory: Path,
    version: str = TERRAFORM_VERSION,
    platforms: tuple[str, ...] = TERRAFORM_PLATFORMS,
    **archive_options: object,
) -> tuple[dict[str, object], Path, Path]:
    """Build a complete local provider release.

    Returns the ``terraform_provider`` manifest entry, the SHA256SUMS path, and
    the directory holding the archives (used as the download source).
    """
    source = directory / "release"
    source.mkdir(parents=True, exist_ok=True)

    archives: dict[str, Path] = {}
    packages: list[dict[str, str]] = []
    for platform in platforms:
        name = f"terraform-provider-streamline_{version}_{platform}.zip"
        archive = source / name
        build_provider_zip(archive, version, platform, **archive_options)  # type: ignore[arg-type]
        archives[name] = archive
        packages.append(
            {
                "platform": platform,
                "url": f"https://example.invalid/v{version}/{name}",
                "sha256": hashlib_sha256(archive),
            }
        )

    checksums = source / f"terraform-provider-streamline_{version}_SHA256SUMS"
    write_checksums(checksums, archives)

    provider = {
        "status": "published",
        "reference": "registry.terraform.io/streamlinelabs/streamline",
        "version": version,
        "packages": packages,
    }
    return provider, checksums, source


def stub_downloads(verifier, source: Path):
    """Replace network downloads with copies from a local release directory."""

    def download(url: str, destination: Path) -> None:
        verifier.require_https(url, "download")
        name = url.rstrip("/").rsplit("/", 1)[-1]
        candidate = source / name
        if not candidate.is_file():
            raise OSError(f"fixture download 404: {url}")
        shutil.copyfile(candidate, destination)

    return download


def fake_terraform(directory: Path, *, succeed: bool) -> Path:
    """Install a `terraform` stub that records its invocation."""
    log = directory / "terraform.log"
    script = directory / "terraform"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f'log="{log}"\n'
        'printf "argv=%s\\n" "$*" >> "$log"\n'
        'printf "config=%s\\n" "${TF_CLI_CONFIG_FILE:-}" >> "$log"\n'
        'cat "${TF_CLI_CONFIG_FILE:-/dev/null}" >> "$log" 2>/dev/null || true\n'
        + ("exit 0\n" if succeed else 'echo "boom" >&2\nexit 1\n'),
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return log


def verify_org_contracts_terraform_setup() -> None:
    """Keep the Terraform-track verifier reproducible and fail-closed in CI."""
    workflow = ROOT / ".github" / "workflows" / "org-contracts.yml"
    text = workflow.read_text(encoding="utf-8")
    required = (
        f"uses: {SETUP_TERRAFORM_ACTION} # v3.1.2",
        f'terraform_version: "{TERRAFORM_CLI_VERSION}"',
        "terraform_wrapper: false",
        "terraform version -json",
        f'EXPECTED_TERRAFORM_VERSION: "{TERRAFORM_CLI_VERSION}"',
        "test-tester-validator.py --terraform-init-fixture",
    )
    for fragment in required:
        if fragment not in text:
            raise AssertionError(
                f"{workflow}: missing pinned Terraform setup fragment {fragment!r}"
            )

    setup_at = text.index(f"uses: {SETUP_TERRAFORM_ACTION}")
    version_check_at = text.index("terraform version -json")
    fixture_at = text.index("test-tester-validator.py --terraform-init-fixture")
    verify_at = text.index(
        "python3 workspace/.github/scripts/verify-tester-artifacts.py"
    )
    if not setup_at < version_check_at < fixture_at < verify_at:
        raise AssertionError(
            f"{workflow}: Terraform must be installed and version-checked before "
            "the real offline fixture and artifact verification"
        )


def verify_real_terraform_init_fixture() -> None:
    """Exercise the filesystem mirror with the actual pinned Terraform binary."""
    terraform = shutil.which("terraform")
    if terraform is None:
        raise RuntimeError("terraform is required for --terraform-init-fixture")

    result = subprocess.run(
        [terraform, "version", "-json"],
        text=True,
        capture_output=True,
        check=True,
    )
    version = json.loads(result.stdout).get("terraform_version")
    if version != TERRAFORM_CLI_VERSION:
        raise AssertionError(
            f"expected Terraform {TERRAFORM_CLI_VERSION}, got {version!r}"
        )

    verifier = load_verifier()
    original_download = verifier.download
    try:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            verifier.verify_terraform_packages(
                provider,
                checksums,
                directory / "real-terraform-init",
            )
    finally:
        verifier.download = original_download


def verify_installer_gate_wiring() -> None:
    """Keep both public release entry points behind the same verifier."""
    publish_readiness = (
        ROOT / "scripts" / "verify-publish-readiness.sh"
    ).read_text(encoding="utf-8")
    launch = (ROOT / "scripts" / "launch.sh").read_text(encoding="utf-8")

    for path, content in (
        ("scripts/verify-publish-readiness.sh", publish_readiness),
        ("scripts/launch.sh", launch),
    ):
        if "--require-installers" not in content:
            raise AssertionError(
                f"{path}: public release gate must require verified installer assets"
            )

    expected_roots = (
        (
            "scripts/verify-publish-readiness.sh",
            publish_readiness,
            'ORG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"',
        ),
        (
            "scripts/launch.sh",
            launch,
            'ORG_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"',
        ),
    )
    for path, content, expected in expected_roots:
        if expected not in content:
            raise AssertionError(
                f"{path}: ORG_DIR must resolve to the parent of the .github repo"
            )

    if "phase1 || true" in launch:
        raise AssertionError(
            "scripts/launch.sh: --all must stop when the readiness phase fails"
        )
    phase_two = re.search(
        r"(?ms)^[ \t]*2\)[ \t]*\n(?P<body>.*?)[ \t]*;;",
        launch,
    )
    if phase_two is None:
        raise AssertionError("scripts/launch.sh: could not find the phase 2 branch")
    body = phase_two.group("body")
    if "phase1" not in body or "phase2" not in body:
        raise AssertionError(
            "scripts/launch.sh: direct phase 2 publication must run phase 1 first"
        )
    if body.index("phase1") > body.index("phase2"):
        raise AssertionError(
            "scripts/launch.sh: phase 1 must precede phase 2 publication"
        )

    if not re.search(r"(?m)^[ \t]+exit 1[ \t]*$", publish_readiness):
        raise AssertionError(
            "scripts/verify-publish-readiness.sh: failures must return a non-zero exit"
        )


def verify_terraform_package_guards() -> None:
    """Exercise Terraform provider package verification without any network.

    A signed checksum manifest only proves digests are authentic. These cases
    pin down the additional property the tester program needs: that the
    declared package set actually exists, matches the signed digests, and
    contains an installable ``terraform-provider-streamline_v<version>``.
    """
    verifier = load_verifier()

    def expect_failure(callable_, label: str, *, expect: str | None = None) -> None:
        try:
            callable_()
        except (ValueError, KeyError, OSError) as error:
            if expect is not None and expect not in str(error):
                raise AssertionError(
                    f"{label}: expected message containing {expect!r}, got {error}"
                ) from None
            return
        raise AssertionError(f"{label} should have failed closed")

    original_download = verifier.download
    original_environ_path = os.environ.get("PATH", "")
    default_terraform_dir = Path(tempfile.mkdtemp(prefix="terraform-test-bin-"))
    fake_terraform(default_terraform_dir, succeed=True)
    os.environ["PATH"] = (
        f"{default_terraform_dir}{os.pathsep}{original_environ_path}"
    )
    try:
        # -- happy path ---------------------------------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            verifier.verify_terraform_packages(
                provider, checksums, directory / "work-ok"
            )

        # -- missing Terraform must fail the enabled track ----------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            empty_bin = directory / "empty-bin"
            empty_bin.mkdir()
            saved_path = os.environ["PATH"]
            try:
                os.environ["PATH"] = str(empty_bin)
                expect_failure(
                    lambda: verifier.verify_terraform_packages(
                        provider, checksums, directory / "work-no-terraform"
                    ),
                    "missing Terraform executable",
                    expect="terraform executable is required",
                )
            finally:
                os.environ["PATH"] = saved_path

        # -- digest mismatch against the signed manifest -------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            # Repack one archive so it no longer matches its signed digest.
            tampered = source / f"terraform-provider-streamline_{TERRAFORM_VERSION}_linux_amd64.zip"
            build_provider_zip(
                tampered,
                TERRAFORM_VERSION,
                "linux_amd64",
                payload=b"tampered binary",
            )
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    provider, checksums, directory / "work-tamper"
                ),
                "archive that does not match the signed checksum",
                expect="signed",
            )

        # -- declared package absent from the signed manifest (unknown) ----
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            rogue = dict(provider)
            rogue["packages"] = provider["packages"] + [
                {
                    "platform": "freebsd_amd64",
                    "url": (
                        f"https://example.invalid/v{TERRAFORM_VERSION}/"
                        f"terraform-provider-streamline_{TERRAFORM_VERSION}_freebsd_amd64.zip"
                    ),
                    "sha256": "e" * 64,
                }
            ]
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    rogue, checksums, directory / "work-unknown"
                ),
                "package absent from the signed checksum manifest",
                expect="absent from the signed checksum manifest",
            )

        # -- signed package the manifest fails to declare (missing) --------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            partial = dict(provider)
            partial["packages"] = provider["packages"][:-1]
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    partial, checksums, directory / "work-missing"
                ),
                "signed package that is not declared",
                expect="does not declare",
            )

        # -- opposite-version archive --------------------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory, version="0.2.0")
            verifier.download = stub_downloads(verifier, source)
            mismatched = dict(provider)
            mismatched["version"] = TERRAFORM_VERSION
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    mismatched, checksums, directory / "work-version"
                ),
                "signed manifest covering a different version",
                expect="but terraform_provider.version is",
            )

        # -- a package URL naming another version --------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            swapped = json.loads(json.dumps(provider))
            swapped["packages"][0]["url"] = (
                f"https://example.invalid/v{TERRAFORM_VERSION}/"
                "terraform-provider-streamline_0.2.0_darwin_amd64.zip"
            )
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    swapped, checksums, directory / "work-swap"
                ),
                "declared archive built for another version",
                expect="declares version",
            )

        # -- missing required platform --------------------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(
                directory, platforms=("linux_amd64", "darwin_arm64")
            )
            verifier.download = stub_downloads(verifier, source)
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    provider, checksums, directory / "work-platforms"
                ),
                "package set missing required platforms",
                expect="missing required platforms",
            )

        # -- empty / absent package declaration ------------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            for label, packages in (("absent", None), ("empty", [])):
                broken = dict(provider)
                if packages is None:
                    broken.pop("packages")
                else:
                    broken["packages"] = packages
                expect_failure(
                    lambda broken=broken: verifier.verify_terraform_packages(
                        broken, checksums, directory / f"work-{label}"
                    ),
                    f"{label} package declaration",
                    expect="must list the provider archives",
                )

        # -- archive layout problems -----------------------------------------
        layout_cases: list[tuple[str, dict[str, object], str]] = [
            (
                "executable named for another version",
                {"executable_name": "terraform-provider-streamline_v0.2.0"},
                "does not contain",
            ),
            (
                "no provider executable at all",
                {"executable_name": "README.md"},
                "does not contain",
            ),
            (
                "empty provider executable",
                {"payload": b""},
                "is empty",
            ),
            (
                "provider executable without the executable bit",
                {"mode": 0o644},
                "not marked executable",
            ),
            (
                "two candidate provider executables",
                {"extra_members": ("terraform-provider-streamline_v9.9.9",)},
                "exactly one provider executable",
            ),
            (
                "path traversal member",
                {"extra_members": ("../../etc/passwd",)},
                "unsafe archive member path",
            ),
        ]
        for label, options, expected in layout_cases:
            with tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                provider, checksums, source = make_release(directory, **options)
                verifier.download = stub_downloads(verifier, source)
                expect_failure(
                    lambda: verifier.verify_terraform_packages(
                        provider, checksums, directory / "work-layout"
                    ),
                    label,
                    expect=expected,
                )

        # -- malformed / empty checksum manifests -----------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)

            malformed = source / "malformed-SHA256SUMS"
            malformed.write_text("not-a-checksum line\n", encoding="utf-8")
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    provider, malformed, directory / "work-malformed"
                ),
                "malformed checksum manifest",
                expect="is not a SHA-256 entry",
            )

            empty = source / "empty-SHA256SUMS"
            empty.write_text("\n", encoding="utf-8")
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    provider, empty, directory / "work-empty-sums"
                ),
                "empty checksum manifest",
                expect="no checksum entries",
            )

            unrelated = source / "unrelated-SHA256SUMS"
            unrelated.write_text(f"{'a' * 64}  NOTICE.txt\n", encoding="utf-8")
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    provider, unrelated, directory / "work-unrelated"
                ),
                "checksum manifest without provider archives",
                expect="lists no",
            )

        # -- malformed provider reference --------------------------------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            bad_reference = dict(provider)
            bad_reference["reference"] = "streamline"
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    bad_reference, checksums, directory / "work-reference"
                ),
                "malformed provider reference",
                expect="<hostname>/<namespace>/<type>",
            )

        # -- offline `terraform init` against the generated mirror --------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            bin_dir = directory / "bin"
            bin_dir.mkdir()
            log = fake_terraform(bin_dir, succeed=True)
            os.environ["PATH"] = f"{bin_dir}{os.pathsep}{original_environ_path}"
            work = directory / "work-terraform"
            verifier.verify_terraform_packages(provider, checksums, work)

            recorded = log.read_text(encoding="utf-8")
            for fragment in ("init", "-backend=false", "filesystem_mirror"):
                if fragment not in recorded:
                    raise AssertionError(
                        f"terraform init was not invoked correctly; {fragment!r} "
                        f"missing from:\n{recorded}"
                    )
            # The mirror must use Terraform's packed filesystem layout.
            mirror = (
                work
                / "terraform-mirror"
                / "registry.terraform.io"
                / "streamlinelabs"
                / "streamline"
            )
            expected_archive = (
                mirror
                / f"terraform-provider-streamline_{TERRAFORM_VERSION}_linux_amd64.zip"
            )
            if not expected_archive.is_file():
                raise AssertionError(
                    f"local filesystem mirror is missing {expected_archive}"
                )

        # -- a failing `terraform init` must fail the verification ---------------
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            provider, checksums, source = make_release(directory)
            verifier.download = stub_downloads(verifier, source)
            bin_dir = directory / "bin"
            bin_dir.mkdir()
            fake_terraform(bin_dir, succeed=False)
            os.environ["PATH"] = f"{bin_dir}{os.pathsep}{original_environ_path}"
            expect_failure(
                lambda: verifier.verify_terraform_packages(
                    provider, checksums, directory / "work-tf-fail"
                ),
                "failing terraform init",
                expect="could not install the declared provider version",
            )
    finally:
        verifier.download = original_download
        os.environ["PATH"] = original_environ_path
        shutil.rmtree(default_terraform_dir)


def verify_artifact_guards() -> None:
    """Exercise the fail-closed guards in scripts/verify-tester-artifacts.py."""
    spec = importlib.util.spec_from_file_location(
        "tester_artifacts", ROOT / "scripts" / "verify-tester-artifacts.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load tester artifact verifier module")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)

    def expect_failure(callable_, label: str) -> None:
        try:
            callable_()
        except (ValueError, KeyError):
            return
        raise AssertionError(f"{label} should have failed closed")

    expect_failure(
        lambda: verifier.require_https("http://example.invalid/a", "url"),
        "plain HTTP artifact URL",
    )
    expect_failure(
        lambda: verifier.require_https("file:///etc/passwd", "url"),
        "local file artifact URL",
    )
    if verifier.require_https("https://example.invalid/a", "url") != (
        "https://example.invalid/a"
    ):
        raise AssertionError("HTTPS artifact URLs must be accepted")

    blocked_manifest = {
        "program_status": "blocked",
        "supported_tracks": [],
    }
    if verifier.tracks_to_verify(blocked_manifest, set()):
        raise AssertionError("blocked artifact verification must skip by default")
    expect_failure(
        lambda: verifier.tracks_to_verify(
            blocked_manifest, set(verifier.INSTALLER_TRACKS)
        ),
        "required installer tracks on a blocked manifest",
    )
    ready_manifest = {
        "program_status": "ready",
        "supported_tracks": ["core-cli", "desktop"],
    }
    if verifier.tracks_to_verify(
        ready_manifest, set(verifier.INSTALLER_TRACKS)
    ) != set(verifier.INSTALLER_TRACKS):
        raise AssertionError("required installer tracks must be selected exactly")
    expect_failure(
        lambda: verifier.tracks_to_verify(
            {
                "program_status": "ready",
                "supported_tracks": ["core-cli"],
            },
            set(verifier.INSTALLER_TRACKS),
        ),
        "ready manifest missing a required installer track",
    )
    if "docker" in verifier.required_tools(set(verifier.INSTALLER_TRACKS)):
        raise AssertionError("blob-only installer verification must not require Docker")

    installer_manifest = {
        "release_candidate": TERRAFORM_VERSION,
        "artifacts": {
            "core_archives": {
                "status": "published",
                "items": [
                    {"platform": platform}
                    for platform in sorted(verifier.REQUIRED_CORE_ARCHIVES)
                ],
            },
            "desktop_installers": {
                "status": "published",
                "items": [
                    {"platform": platform}
                    for platform in sorted(verifier.REQUIRED_DESKTOP_INSTALLERS)
                ],
            },
        },
    }
    verified_labels: list[str] = []
    original_verify_blob = verifier.verify_blob
    verifier.verify_blob = (
        lambda item, release_candidate, directory, label: verified_labels.append(label)
    )
    try:
        verifier.verify_tracks(
            installer_manifest,
            set(verifier.INSTALLER_TRACKS),
            verify_program_evidence=False,
        )
    finally:
        verifier.verify_blob = original_verify_blob
    expected_labels = {
        *(f"core-{index}" for index in range(len(verifier.REQUIRED_CORE_ARCHIVES))),
        *(
            f"desktop-{index}"
            for index in range(len(verifier.REQUIRED_DESKTOP_INSTALLERS))
        ),
    }
    if set(verified_labels) != expected_labels:
        raise AssertionError(
            "installer gate did not verify every required core/desktop asset: "
            f"{verified_labels}"
        )

    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)

        def installer(name: str, content: str, executable: bool = True) -> Path:
            path = directory / name
            path.write_text(content, encoding="utf-8")
            if executable:
                path.chmod(
                    path.stat().st_mode
                    | stat.S_IXUSR
                    | stat.S_IXGRP
                    | stat.S_IXOTH
                )
            return path

        active = installer(
            "active.sh",
            "#!/usr/bin/env bash\n"
            "# The old installer was disabled before release assets existed.\n"
            "set -euo pipefail\n"
            "download_release() {\n"
            "  curl -fsSLo \"$1\" \"$2\"\n"
            "}\n"
            "download_release \"$TMPDIR/streamline.tgz\" "
            "\"https://example.invalid/streamline.tgz\"\n",
        )
        verifier.verify_installer_script(active)

        disabled = installer(
            "disabled.sh",
            "#!/usr/bin/env bash\n"
            "echo 'The installer is temporarily disabled.' >&2\n"
            "exit 1\n",
        )
        expect_failure(
            lambda: verifier.verify_installer_script(disabled),
            "explicitly disabled installer",
        )

        dead_code = installer(
            "dead-code.sh",
            "#!/usr/bin/env bash\n"
            "exit 1\n"
            "curl -fsSLo /tmp/streamline https://example.invalid/streamline\n",
        )
        expect_failure(
            lambda: verifier.verify_installer_script(dead_code),
            "installer that exits before its download",
        )

        inert = installer(
            "inert.sh",
            "#!/usr/bin/env bash\n"
            "echo 'Build Streamline from source.'\n",
        )
        expect_failure(
            lambda: verifier.verify_installer_script(inert),
            "installer with no installation action",
        )

        non_executable = installer(
            "non-executable.sh",
            "#!/usr/bin/env bash\ncurl -fsS https://example.invalid/a\n",
            executable=False,
        )
        expect_failure(
            lambda: verifier.verify_installer_script(non_executable),
            "non-executable installer",
        )

        invalid_shell = installer(
            "invalid.sh",
            "#!/usr/bin/env bash\nif true; then\ncurl -fsS https://example.invalid/a\n",
        )
        expect_failure(
            lambda: verifier.verify_installer_script(invalid_shell),
            "installer with invalid shell syntax",
        )

    published_but_empty = {"core_archives": {"status": "published", "items": []}}
    expect_failure(
        lambda: verifier.artifact_items(published_but_empty, "core_archives"),
        "published artifact with no items",
    )
    unpublished = {"core_archives": {"status": "unpublished", "items": [{}]}}
    expect_failure(
        lambda: verifier.artifact_items(unpublished, "core_archives"),
        "unpublished artifact for an enabled track",
    )
    expect_failure(
        lambda: verifier.artifact_items({}, "core_archives"),
        "missing artifact entry",
    )
    partial = {
        "core_archives": {
            "status": "published",
            "items": [{"platform": "x86_64-unknown-linux-gnu"}],
        }
    }
    expect_failure(
        lambda: verifier.artifact_items(
            partial, "core_archives", verifier.REQUIRED_CORE_ARCHIVES
        ),
        "artifact list missing required platforms",
    )
    expect_failure(
        lambda: verifier.verify_image(
            {"status": "published", "reference": "ghcr.io/x:1"}, Path("."), "image"
        ),
        "image without an immutable digest",
    )
    expect_failure(
        lambda: verifier.verify_image(
            {
                "status": "published",
                "reference": "ghcr.io/x:1",
                "digest": "sha256:not-a-digest",
                "signature_identity": "https://github.com/x/y/.github/workflows/z.yml",
                "oidc_issuer": "https://token.actions.githubusercontent.com",
            },
            Path("."),
            "image",
        ),
        "image with a malformed digest",
    )

    published_image = {
        "status": "published",
        "reference": "ghcr.io/streamlinelabs/streamline:0.3.0-rc.1",
        "digest": f"sha256:{'c' * 64}",
        "signature_identity": (
            "https://github.com/streamlinelabs/streamline-deploy/"
            ".github/workflows/docker-publish.yml@refs/tags/v0.3.0-rc.1"
        ),
        "oidc_issuer": "https://token.actions.githubusercontent.com",
    }
    expect_failure(
        lambda: verifier.verify_image(
            {key: value for key, value in published_image.items() if key != "status"},
            Path("."),
            "image",
        ),
        "image with a missing status",
    )
    expect_failure(
        lambda: verifier.verify_image(
            {**published_image, "status": None}, Path("."), "image"
        ),
        "image with a null status",
    )
    expect_failure(
        lambda: verifier.verify_image(
            {**published_image, "status": "unpublished"}, Path("."), "image"
        ),
        "unpublished image for an enabled track",
    )
    expect_failure(
        lambda: verifier.verify_image(
            {key: value for key, value in published_image.items() if key != "status"},
            Path("."),
            "image",
            "unpublished",
        ),
        "nested image inheriting an unpublished status",
    )
    expect_failure(
        lambda: verifier.verify_image(
            {**published_image, "status": None}, Path("."), "image", "published"
        ),
        "nested image whose own null status overrides a published parent",
    )
    expect_failure(
        lambda: verifier.verify_image(None, Path("."), "image"),
        "missing image entry",
    )

    # require_published guards the artifact shapes that carry fields directly
    # rather than an items list (terraform, documentation, upgrade, cloud).
    expect_failure(
        lambda: verifier.require_published(
            {"documentation": {"status": "unpublished", "url": "https://e.invalid/d"}},
            "documentation",
            "url",
        ),
        "unpublished artifact for an enabled track",
    )
    expect_failure(
        lambda: verifier.require_published({}, "documentation", "url"),
        "missing artifact entry",
    )
    expect_failure(
        lambda: verifier.require_published(
            {"documentation": {"status": "published", "url": None}},
            "documentation",
            "url",
        ),
        "published artifact with a null required field",
    )
    expect_failure(
        lambda: verifier.require_published(
            {"upgrade": {"status": "published"}}, "upgrade", "instructions_url"
        ),
        "published artifact with a missing required field",
    )
    published_docs = {
        "documentation": {
            "status": "published",
            "url": "https://example.invalid/docs",
            "source_url": "https://example.invalid/docs-src",
        }
    }
    if verifier.require_published(
        published_docs, "documentation", "url", "source_url"
    ) is not published_docs["documentation"]:
        raise AssertionError("a fully published artifact must be returned unchanged")

    # The status guard must not reject a well-formed published image: stub out
    # the external verification tools so only the manifest checks run.
    original_run, original_download = verifier.run, verifier.download
    verifier.run = lambda *command: None
    verifier.download = lambda url, destination: None
    try:
        verifier.verify_image(dict(published_image), Path("."), "image")
        verifier.verify_image(
            {key: value for key, value in published_image.items() if key != "status"},
            Path("."),
            "image",
            "published",
        )
    finally:
        verifier.run, verifier.download = original_run, original_download


if __name__ == "__main__":
    raise SystemExit(main())
