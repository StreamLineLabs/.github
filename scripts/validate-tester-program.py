#!/usr/bin/env python3
"""Validate tester-program structure and release readiness invariants."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
TESTING = ROOT / "TESTING"

REQUIRED_HEADINGS = {
    "README.md": (
        "## Current Status",
        "## Entry Gate",
        "## Tester Tracks",
        "## One Tester Workflow",
        "## Tester Evidence",
        "## Maintainer Workflow",
    ),
    "SCENARIOS.md": (
        "# Release Candidate Scenarios",
        "## CORE-001 -",
        "## CORE-002 -",
        "## SDK-001 -",
        "## DESKTOP-001 -",
        "## CONTAINER-001 -",
        "## K8S-001 -",
        "## UPGRADE-001 -",
        "## TERRAFORM-001 -",
        "## DOCS-001 -",
        "## CLOUD-001 -",
    ),
    "MATRIX.md": (
        "## Recommended Cohorts",
        "## Minimum Environment Coverage",
        "## SDK Coverage",
        "## Interest Questionnaire",
    ),
    "TRIAGE.md": (
        "## Severity",
        "## Triage States",
        "## Triage Checklist",
        "## Release Decision",
    ),
    "RECRUITMENT.md": (
        "## Interest Announcement",
        "## Execution Invitation",
        "## Daily Testing Update",
        "## Test Window Closure",
    ),
}

REQUIRED_FORM_IDS = {
    "safety",
    "release_candidate",
    "scenarios",
    "track",
    "outcome",
    "suggested_severity",
    "environment",
    "results",
    "expected",
    "actual",
    "evidence",
    "regression",
}

REQUIRED_INTEREST_IDS = {
    "tracks",
    "platforms",
    "sdk_experience",
    "streamline_experience",
    "availability",
    "agreement",
}

REQUIRED_SCENARIOS = {
    "CORE-001",
    "CORE-002",
    "SDK-001",
    "SDK-002",
    "DESKTOP-001",
    "CONTAINER-001",
    "K8S-001",
    "UPGRADE-001",
    "TERRAFORM-001",
    "DOCS-001",
    "CLOUD-001",
}

REQUIRED_CORE_ARCHIVES = {
    "aarch64-apple-darwin",
    "x86_64-apple-darwin",
    "aarch64-unknown-linux-gnu",
    "x86_64-unknown-linux-gnu",
}

REQUIRED_DESKTOP_INSTALLERS = {
    "aarch64-apple-darwin",
    "x86_64-apple-darwin",
    "x86_64-unknown-linux-gnu",
    "x86_64-pc-windows-msvc",
}

ALLOWED_TRACKS = {
    "core-cli",
    "sdk",
    "desktop",
    "containers",
    "kubernetes",
    "terraform",
    "upgrade",
    "documentation",
    "cloud",
}

TRACK_ARTIFACTS = {
    "core-cli": {"core_archives"},
    "sdk": {"core_image", "sdk_packages"},
    "desktop": {"desktop_installers"},
    "containers": {"core_image"},
    "kubernetes": {"core_image", "kubernetes_bundle"},
    "terraform": {"terraform_provider", "cloud_environment"},
    "upgrade": {"core_image", "core_archives", "upgrade"},
    "documentation": {"core_archives", "documentation"},
    "cloud": {"core_image", "cloud_environment"},
}

REQUIRED_ARTIFACT_KEYS = {
    "core_image",
    "core_archives",
    "desktop_installers",
    "terraform_provider",
    "sdk_packages",
    "kubernetes_bundle",
    "documentation",
    "upgrade",
    "cloud_environment",
}

ALLOWED_SDKS = {
    "java",
    "python",
    "go",
    "node",
    "rust",
    "dotnet",
    "kotlin",
    "swift",
    "browser",
    "wasm",
}

SDK_SIGNERS = {
    "java": ("streamlinelabs/streamline-java-sdk", "release.yml"),
    "python": ("streamlinelabs/streamline-python-sdk", "release.yml"),
    "go": ("streamlinelabs/streamline-go-sdk", "release.yml"),
    "node": ("streamlinelabs/streamline-node-sdk", "release.yml"),
    "rust": ("streamlinelabs/streamline-rust-sdk", "release.yml"),
    "dotnet": ("streamlinelabs/streamline-dotnet-sdk", "release.yml"),
    "kotlin": ("streamlinelabs/streamline-kotlin-sdk", "release.yml"),
    "swift": ("streamlinelabs/streamline-swift-sdk", "release.yml"),
    "browser": ("streamlinelabs/streamline-browser-sdk", "publish.yml"),
    "wasm": ("streamlinelabs/streamline-wasm-sdk", "release.yml"),
}

OIDC_ISSUER = "https://token.actions.githubusercontent.com"

# Terraform provider packaging, mirrored from the provider's .goreleaser.yml.
# The Terraform Registry protocol requires exactly these names, so declaring a
# package set that does not match them declares something uninstallable.
TERRAFORM_PROVIDER_NAME = "terraform-provider-streamline"
REQUIRED_TERRAFORM_PLATFORMS = {
    "darwin_amd64",
    "darwin_arm64",
    "linux_amd64",
    "linux_arm64",
    "windows_amd64",
}
TERRAFORM_ARCHIVE = re.compile(
    rf"^{re.escape(TERRAFORM_PROVIDER_NAME)}_"
    r"(?P<version>[0-9][0-9A-Za-z.+-]*)_"
    r"(?P<os>[a-z0-9]+)_(?P<arch>[a-z0-9]+)\.zip$"
)
TERRAFORM_REFERENCE = re.compile(
    r"^[a-z0-9.-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$"
)

ARTIFACT_SIGNERS = {
    "core_archives": ("streamlinelabs/streamline", "release.yml"),
    "desktop_installers": ("streamlinelabs/streamline-desktop", "release.yml"),
}

VALID_PROGRAM_STATUSES = {"blocked", "ready", "closed"}

# Statuses an artifact may declare. Only "published" asserts public availability.
VALID_ARTIFACT_STATUSES = {"unpublished", "published"}

# Artifact keys whose nested payloads must stay empty while the program is
# blocked, so a blocked manifest can never imply an available release.
ARTIFACT_ITEM_KEYS = ("core_archives", "desktop_installers", "sdk_packages")


def fail(message: str, failures: list[str]) -> None:
    failures.append(message)


def read_text(path: Path, failures: list[str]) -> str | None:
    """Read a required repository file, recording a failure instead of raising."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        try:
            label = path.relative_to(ROOT)
        except ValueError:
            label = path
        fail(f"could not read required file {label}: {error}", failures)
        return None


def validate_docs(failures: list[str]) -> set[str]:
    for filename, headings in REQUIRED_HEADINGS.items():
        path = TESTING / filename
        if not path.is_file():
            fail(f"missing tester document: TESTING/{filename}", failures)
            continue
        content = path.read_text(encoding="utf-8")
        for heading in headings:
            if heading not in content:
                fail(f"TESTING/{filename}: missing section {heading!r}", failures)
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", content):
            if target.startswith(("http://", "https://", "#")):
                continue
            target_path = (path.parent / target.split("#", 1)[0]).resolve()
            if not target_path.exists():
                fail(f"TESTING/{filename}: broken relative link {target!r}", failures)

    scenarios_path = TESTING / "SCENARIOS.md"
    if not scenarios_path.is_file():
        return set()
    scenario_ids = re.findall(
        r"^## ([A-Z0-9]+-[0-9]{3}) - ",
        scenarios_path.read_text(encoding="utf-8"),
        re.M,
    )
    if len(scenario_ids) != len(set(scenario_ids)):
        fail("TESTING/SCENARIOS.md contains duplicate scenario IDs", failures)
    missing_required = REQUIRED_SCENARIOS - set(scenario_ids)
    if missing_required:
        fail(f"TESTING/SCENARIOS.md is missing scenarios: {sorted(missing_required)}", failures)

    for filename in ("README.md", "MATRIX.md"):
        content = read_text(TESTING / filename, failures)
        if content is None:
            continue
        references = set(re.findall(r"\b[A-Z0-9]+-[0-9]{3}\b", content))
        scenario_prefixes = {scenario_id.split("-", 1)[0] for scenario_id in scenario_ids}
        scenario_references = {
            reference
            for reference in references
            if reference.split("-", 1)[0] in scenario_prefixes
        }
        undefined = scenario_references - set(scenario_ids)
        if undefined:
            fail(f"TESTING/{filename} references undefined scenarios: {sorted(undefined)}", failures)

    matrix = read_text(TESTING / "MATRIX.md", failures)
    if matrix is None:
        return set(scenario_ids)
    for scenario_id in scenario_ids:
        if scenario_id not in matrix and scenario_id != "CLOUD-001":
            fail(f"TESTING/MATRIX.md does not reference {scenario_id}", failures)
    return set(scenario_ids)


def validate_terraform_packages(
    provider: dict[str, object], release_candidate: str, failures: list[str]
) -> None:
    """Validate the declared Terraform provider package set.

    A signed checksum manifest proves the digests are authentic, not that any
    installable package exists. The manifest must therefore declare the package
    URLs and platforms so the artifact verifier can download each archive, hash
    it against the signed checksums, and confirm the executable layout.
    """
    packages = provider.get("packages")
    if not isinstance(packages, list):
        fail("terraform_provider.packages must be a list", failures)
        return
    if not packages:
        fail(
            "terraform_provider.packages must declare the provider archives "
            "(URL, platform, sha256) for an enabled terraform track",
            failures,
        )
        return

    platforms: set[str] = set()
    seen_urls: set[str] = set()
    for index, package in enumerate(packages):
        label = f"terraform_provider.packages[{index}]"
        if not isinstance(package, dict):
            fail(f"{label} must be an object", failures)
            continue

        platform = package.get("platform")
        if not isinstance(platform, str) or not platform:
            fail(f"{label}.platform is required", failures)
            platform = None
        elif platform in platforms:
            fail(f"{label}.platform {platform!r} is declared more than once", failures)
        else:
            platforms.add(platform)

        digest = package.get("sha256")
        if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
            fail(f"{label}.sha256 must be a lowercase SHA-256 digest", failures)

        url = package.get("url")
        require_https(f"{label}.url", url, failures)
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        if url in seen_urls:
            fail(f"{label}.url is declared more than once", failures)
        seen_urls.add(url)
        if not identifies_release(url, release_candidate):
            fail(f"{label}.url does not identify {release_candidate}", failures)

        filename = url.rstrip("/").rsplit("/", 1)[-1]
        match = TERRAFORM_ARCHIVE.match(filename)
        if match is None:
            fail(
                f"{label}.url must end in {TERRAFORM_PROVIDER_NAME}"
                f"_<version>_<os>_<arch>.zip, got {filename!r}",
                failures,
            )
            continue
        # An archive built for another version is the failure mode this whole
        # check exists to catch: it is signed, it hashes correctly, and it
        # installs the wrong provider.
        if match.group("version") != release_candidate:
            fail(
                f"{label}: archive {filename!r} declares version "
                f"{match.group('version')!r}, not {release_candidate!r}",
                failures,
            )
        archive_platform = f"{match.group('os')}_{match.group('arch')}"
        if platform is not None and archive_platform != platform:
            fail(
                f"{label}.platform is {platform!r} but the archive name says "
                f"{archive_platform!r}",
                failures,
            )

    missing = REQUIRED_TERRAFORM_PLATFORMS - platforms
    if missing:
        fail(
            f"terraform_provider.packages is missing required platforms: "
            f"{sorted(missing)}",
            failures,
        )


def validate_artifact_items(
    name: str,
    artifact: dict[str, object],
    required_platforms: set[str],
    release_candidate: str,
    failures: list[str],
) -> None:
    if artifact.get("status") != "published":
        fail(f"artifact {name} must be published before testing", failures)
    items = artifact.get("items")
    if not isinstance(items, list):
        fail(f"artifact {name}.items must be a list", failures)
        return

    platforms: set[str] = set()
    signer_repository, signer_workflow = ARTIFACT_SIGNERS[name]
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            fail(f"artifact {name}.items[{index}] must be an object", failures)
            continue
        platform = item.get("platform")
        url = item.get("url")
        sha256 = item.get("sha256")
        if isinstance(platform, str):
            platforms.add(platform)
        if not isinstance(url, str) or not url.startswith("https://"):
            fail(f"artifact {name}.items[{index}].url must be HTTPS", failures)
        elif not identifies_release(url, release_candidate):
            fail(
                f"artifact {name}.items[{index}].url does not identify "
                f"{release_candidate}",
                failures,
            )
        if not isinstance(sha256, str) or re.fullmatch(r"[a-f0-9]{64}", sha256) is None:
            fail(f"artifact {name}.items[{index}].sha256 must be a lowercase SHA-256", failures)
        for field in ("signature_url", "certificate_url", "provenance_url"):
            field_value = item.get(field)
            require_https(f"artifact {name}.items[{index}].{field}", field_value, failures)
            if isinstance(field_value, str) and not identifies_release(
                field_value, release_candidate
            ):
                fail(
                    f"artifact {name}.items[{index}].{field} does not identify "
                    f"{release_candidate}",
                    failures,
                )
        validate_signature_identity(
            f"artifact {name}.items[{index}].signature_identity",
            item.get("signature_identity"),
            signer_repository,
            signer_workflow,
            release_candidate,
            failures,
        )
        if item.get("oidc_issuer") != OIDC_ISSUER:
            fail(
                f"artifact {name}.items[{index}].oidc_issuer must be {OIDC_ISSUER}",
                failures,
            )

    missing = required_platforms - platforms
    if missing:
        fail(f"artifact {name} missing platforms: {sorted(missing)}", failures)


def require_https(field: str, value: object, failures: list[str]) -> None:
    if not isinstance(value, str) or not value.startswith("https://"):
        fail(f"{field} must be an HTTPS URL", failures)


def identifies_release(value: str, release_candidate: str) -> bool:
    return re.search(
        rf"(?:^|[^A-Za-z0-9.])v?{re.escape(release_candidate)}"
        rf"(?![A-Za-z0-9.+-])",
        value,
    ) is not None


def validate_signature_identity(
    field: str,
    value: object,
    repository: str,
    workflow: str,
    release_candidate: str,
    failures: list[str],
) -> None:
    expected = (
        f"https://github.com/{repository}/.github/workflows/{workflow}"
        f"@refs/tags/v{release_candidate}"
    )
    if not isinstance(value, str) or value.lower() != expected.lower():
        fail(f"{field} must equal the approved workflow identity {expected}", failures)


def parse_timestamp(field: str, value: object, failures: list[str]) -> datetime | None:
    if not isinstance(value, str):
        fail(f"{field} must be a timezone-qualified ISO-8601 timestamp", failures)
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        fail(f"{field} must be a valid ISO-8601 timestamp", failures)
        return None
    if timestamp.tzinfo is None:
        fail(f"{field} must include a timezone", failures)
        return None
    return timestamp


def verify_github_owner(owner: str, failures: list[str]) -> None:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        fail("GITHUB_TOKEN is required with --verify-github-owners", failures)
        return

    handle = owner.removeprefix("@")
    is_team = "/" in handle
    if is_team:
        organization, team = handle.split("/", 1)
        api_path = (
            f"/orgs/{organization}/teams/{team}/repos/"
            "streamlinelabs/.github"
        )
        # The repository media type is required for the team endpoint to return
        # a permissions payload instead of an empty 204 response.
        accept = "application/vnd.github.v3.repository+json"
    else:
        api_path = (
            f"/repos/streamlinelabs/.github/collaborators/{handle}/permission"
        )
        accept = "application/vnd.github+json"

    request = Request(
        f"https://api.github.com{api_path}",
        headers=github_headers(token, accept),
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = response.read()
    except HTTPError as error:
        fail(f"{owner} does not have verifiable triage access (HTTP {error.code})", failures)
        return
    except (URLError, OSError) as error:
        fail(f"could not verify GitHub owner {owner}: {error}", failures)
        return

    try:
        data = json.loads(payload)
    except (ValueError, TypeError) as error:
        fail(f"could not parse triage access response for {owner}: {error}", failures)
        return
    if not isinstance(data, dict):
        fail(f"unexpected triage access response for {owner}", failures)
        return
    if not is_team:
        if data.get("permission") not in {"triage", "write", "maintain", "admin"}:
            fail(f"{owner} does not have triage-or-higher repository access", failures)
    else:
        permissions = data.get("permissions", {})
        if not isinstance(permissions, dict) or not any(
            permissions.get(permission)
            for permission in ("triage", "push", "maintain", "admin")
        ):
            fail(f"{owner} does not have triage-or-higher repository access", failures)


def github_headers(
    token: str, accept: str = "application/vnd.github+json"
) -> dict[str, str]:
    return {
        "Accept": accept,
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def validate_blocked_manifest(manifest: dict[str, object], failures: list[str]) -> None:
    """Enforce that a blocked manifest cannot imply an available release.

    A blocked program is the honest default. It must document why it is blocked
    and must never carry published artifacts, passing smoke checks, or open
    tracks that would let a tester infer readiness from the manifest alone.
    """
    blockers = manifest.get("known_blockers")
    if not isinstance(blockers, list) or not blockers:
        fail("blocked tester program must list known_blockers", failures)
    elif not all(isinstance(blocker, str) and blocker.strip() for blocker in blockers):
        fail("known_blockers entries must be non-empty strings", failures)

    tracks = manifest.get("supported_tracks")
    if not isinstance(tracks, list) or tracks:
        fail("blocked tester program must not enable supported_tracks", failures)
    sdks = manifest.get("supported_sdks")
    if not isinstance(sdks, list) or sdks:
        fail("blocked tester program must not enable supported_sdks", failures)

    smoke_checks = manifest.get("smoke_checks")
    if not isinstance(smoke_checks, dict):
        fail("smoke_checks must be an object", failures)
    elif smoke_checks.get("status") == "passed":
        fail("blocked tester program must not report passed smoke_checks", failures)

    # Optional identity fields may be pre-populated while preparing a window,
    # but they must still be well-formed so they cannot be quietly wrong.
    release_candidate = manifest.get("release_candidate")
    if release_candidate is not None and (
        not isinstance(release_candidate, str)
        or re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-rc\.[0-9]+", release_candidate) is None
    ):
        fail("release_candidate must be null or use the form X.Y.Z-rc.N", failures)
    commit_sha = manifest.get("commit_sha")
    if commit_sha is not None and (
        not isinstance(commit_sha, str)
        or re.fullmatch(r"[a-f0-9]{40}", commit_sha) is None
    ):
        fail("commit_sha must be null or a full lowercase 40-character Git SHA", failures)

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        fail("artifacts must be an object", failures)
        return
    missing_artifacts = REQUIRED_ARTIFACT_KEYS - set(artifacts)
    if missing_artifacts:
        fail(f"release manifest missing artifacts: {sorted(missing_artifacts)}", failures)
    for name in sorted(REQUIRED_ARTIFACT_KEYS & set(artifacts)):
        artifact = artifacts[name]
        if not isinstance(artifact, dict):
            fail(f"{name} must be an object", failures)
            continue
        artifact_status = artifact.get("status")
        if artifact_status not in VALID_ARTIFACT_STATUSES:
            fail(
                f"{name}.status must be one of {sorted(VALID_ARTIFACT_STATUSES)}",
                failures,
            )
        if artifact_status == "published":
            fail(
                f"{name} must not claim published while program_status is blocked",
                failures,
            )
        if name in ARTIFACT_ITEM_KEYS:
            items = artifact.get("items")
            if not isinstance(items, list):
                fail(f"{name}.items must be a list", failures)
            elif items:
                fail(
                    f"{name}.items must be empty while program_status is blocked",
                    failures,
                )
        if name == "terraform_provider":
            # Same honesty rule as `items`: a blocked program must not advertise
            # downloadable provider archives.
            packages = artifact.get("packages")
            if not isinstance(packages, list):
                fail(f"{name}.packages must be a list", failures)
            elif packages:
                fail(
                    f"{name}.packages must be empty while program_status is blocked",
                    failures,
                )


def validate_manifest(
    path: Path, failures: list[str], verify_owners: bool = False
) -> None:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"invalid TESTING/release-candidate.json: {error}", failures)
        return
    if not isinstance(manifest, dict):
        fail("release candidate manifest must be a JSON object", failures)
        return

    if manifest.get("schema_version") != 1:
        fail("release candidate schema_version must be 1", failures)
    status = manifest.get("program_status")
    if status not in VALID_PROGRAM_STATUSES:
        fail("program_status must be blocked, ready, or closed", failures)
        return

    channel = manifest.get("channel")
    if not isinstance(channel, str) or not channel.strip():
        fail("channel must be a non-empty string", failures)

    if status == "blocked":
        validate_blocked_manifest(manifest, failures)
        return

    test_window = manifest.get("test_window")
    triage = manifest.get("triage")
    smoke_checks = manifest.get("smoke_checks")
    artifacts = manifest.get("artifacts")
    for field, value in (
        ("test_window", test_window),
        ("triage", triage),
        ("smoke_checks", smoke_checks),
        ("artifacts", artifacts),
    ):
        if not isinstance(value, dict):
            fail(f"{field} must be an object", failures)
    if not all(
        isinstance(value, dict)
        for value in (test_window, triage, smoke_checks, artifacts)
    ):
        return

    required_values = {
        "release_candidate": manifest.get("release_candidate"),
        "commit_sha": manifest.get("commit_sha"),
        "test_window.starts_at": test_window.get("starts_at"),
        "test_window.ends_at": test_window.get("ends_at"),
        "triage.primary_owner": triage.get("primary_owner"),
        "triage.backup_owner": triage.get("backup_owner"),
        "known_issues_url": manifest.get("known_issues_url"),
    }
    for field, value in required_values.items():
        if not value:
            fail(f"{field} is required when program_status is {status}", failures)

    release_candidate = manifest.get("release_candidate")
    if not isinstance(release_candidate, str) or re.fullmatch(
        r"[0-9]+\.[0-9]+\.[0-9]+-rc\.[0-9]+", release_candidate
    ) is None:
        fail("release_candidate must use the form X.Y.Z-rc.N", failures)
        release_candidate_text = ""
    else:
        release_candidate_text = release_candidate

    commit_sha = manifest.get("commit_sha")
    if not isinstance(commit_sha, str) or re.fullmatch(r"[a-f0-9]{40}", commit_sha) is None:
        fail("commit_sha must be a full lowercase 40-character Git SHA", failures)

    starts_at = parse_timestamp("test_window.starts_at", test_window.get("starts_at"), failures)
    ends_at = parse_timestamp("test_window.ends_at", test_window.get("ends_at"), failures)
    if starts_at and ends_at and starts_at >= ends_at:
        fail("test_window.starts_at must be earlier than ends_at", failures)
    if status == "ready" and ends_at and ends_at <= datetime.now(timezone.utc):
        fail("a ready test window must not already be expired", failures)

    response_hours = triage.get("initial_response_hours")
    if not isinstance(response_hours, int) or response_hours <= 0:
        fail("triage.initial_response_hours must be a positive integer", failures)
    owner_segment = r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}"
    owner_pattern = re.compile(rf"^@{owner_segment}(?:/{owner_segment})?$")
    primary_owner = triage.get("primary_owner")
    backup_owner = triage.get("backup_owner")
    for field, owner in (
        ("triage.primary_owner", primary_owner),
        ("triage.backup_owner", backup_owner),
    ):
        if not isinstance(owner, str) or owner_pattern.fullmatch(owner.strip()) is None:
            fail(f"{field} must be a GitHub user or team handle", failures)
        elif re.search(
            r"(?:^|[-/])(tbd|todo|owner|maintainer|example)(?:$|-)",
            owner.lstrip("@"),
            re.I,
        ):
            fail(f"{field} must not use a placeholder owner", failures)
    if (
        isinstance(primary_owner, str)
        and isinstance(backup_owner, str)
        and primary_owner.strip().lower() == backup_owner.strip().lower()
    ):
        fail("triage primary and backup owners must be different", failures)
    if verify_owners:
        if isinstance(primary_owner, str):
            verify_github_owner(primary_owner, failures)
        if isinstance(backup_owner, str):
            verify_github_owner(backup_owner, failures)

    tracks = manifest.get("supported_tracks")
    if not isinstance(tracks, list) or not tracks:
        fail("supported_tracks must list the tracks open for this test window", failures)
        return
    if not all(isinstance(track, str) for track in tracks):
        fail("supported_tracks entries must be strings", failures)
        return
    if len(tracks) != len(set(tracks)):
        fail("supported_tracks must not contain duplicates", failures)
    unknown_tracks = set(tracks) - ALLOWED_TRACKS
    if unknown_tracks:
        fail(f"supported_tracks contains unknown tracks: {sorted(unknown_tracks)}", failures)
        return

    if "sdk" not in tracks and manifest.get("supported_sdks"):
        fail(
            "supported_sdks must be empty unless the sdk track is enabled",
            failures,
        )

    if smoke_checks.get("status") != "passed":
        fail("smoke_checks.status must be passed before testing", failures)
    smoke_completed_at = parse_timestamp(
        "smoke_checks.completed_at", smoke_checks.get("completed_at"), failures
    )
    if smoke_checks.get("release_candidate") != release_candidate_text:
        fail("smoke_checks.release_candidate must match release_candidate", failures)
    if smoke_checks.get("commit_sha") != commit_sha:
        fail("smoke_checks.commit_sha must match commit_sha", failures)
    if smoke_completed_at and starts_at and smoke_completed_at > starts_at:
        fail("smoke checks must complete no later than the test window start", failures)
    if smoke_completed_at and smoke_completed_at > datetime.now(timezone.utc):
        fail("smoke checks cannot be completed in the future", failures)
    if (
        smoke_completed_at
        and starts_at
        and (starts_at - smoke_completed_at).total_seconds() > 72 * 60 * 60
    ):
        fail("smoke checks must complete within 72 hours before the test window", failures)
    smoke_evidence_url = smoke_checks.get("evidence_url")
    require_https("smoke_checks.evidence_url", smoke_evidence_url, failures)
    if isinstance(smoke_evidence_url, str) and not identifies_release(
        smoke_evidence_url, release_candidate_text
    ):
        fail("smoke_checks.evidence_url must identify the release candidate", failures)
    require_https("known_issues_url", manifest.get("known_issues_url"), failures)

    missing_artifacts = REQUIRED_ARTIFACT_KEYS - set(artifacts)
    if missing_artifacts:
        fail(f"release manifest missing artifacts: {sorted(missing_artifacts)}", failures)
        return

    required_for_tracks = set().union(*(TRACK_ARTIFACTS[track] for track in tracks))
    artifact_objects: dict[str, dict[str, object]] = {}
    for name in REQUIRED_ARTIFACT_KEYS:
        artifact = artifacts[name]
        if not isinstance(artifact, dict):
            fail(f"{name} must be an object", failures)
        else:
            artifact_objects[name] = artifact
            if artifact.get("status") not in VALID_ARTIFACT_STATUSES:
                fail(
                    f"{name}.status must be one of {sorted(VALID_ARTIFACT_STATUSES)}",
                    failures,
                )
    if len(artifact_objects) != len(REQUIRED_ARTIFACT_KEYS):
        return

    if "core_image" in required_for_tracks:
        image = artifact_objects["core_image"]
        if image.get("status") != "published":
            fail("core_image.status must be published before testing", failures)
        reference = image.get("reference")
        if not isinstance(reference, str) or not identifies_release(
            reference, release_candidate_text
        ):
            fail("core_image.reference must identify the release candidate", failures)
        if not isinstance(image.get("digest"), str) or re.fullmatch(
            r"sha256:[a-f0-9]{64}", image["digest"]
        ) is None:
            fail("core_image.digest must be an immutable sha256 digest", failures)
        validate_signature_identity(
            "core_image.signature_identity",
            image.get("signature_identity"),
            "streamlinelabs/streamline-deploy",
            "docker-publish.yml",
            release_candidate_text,
            failures,
        )
        if image.get("oidc_issuer") != OIDC_ISSUER:
            fail(f"core_image.oidc_issuer must be {OIDC_ISSUER}", failures)
        provenance_url = image.get("provenance_url")
        require_https("core_image.provenance_url", provenance_url, failures)
        if isinstance(provenance_url, str) and not identifies_release(
            provenance_url, release_candidate_text
        ):
            fail("core_image.provenance_url must identify the release candidate", failures)

    if "core_archives" in required_for_tracks:
        validate_artifact_items(
            "core_archives",
            artifact_objects["core_archives"],
            REQUIRED_CORE_ARCHIVES,
            release_candidate_text,
            failures,
        )

    if "desktop_installers" in required_for_tracks:
        validate_artifact_items(
            "desktop_installers",
            artifact_objects["desktop_installers"],
            REQUIRED_DESKTOP_INSTALLERS,
            release_candidate_text,
            failures,
        )

    if "terraform_provider" in required_for_tracks:
        provider = artifact_objects["terraform_provider"]
        if provider.get("status") != "published":
            fail("terraform_provider.status must be published before testing", failures)
        if provider.get("version") != release_candidate_text:
            fail("terraform_provider.version must match release_candidate", failures)
        if not provider.get("reference"):
            fail("terraform_provider.reference is required before testing", failures)
        elif not TERRAFORM_REFERENCE.match(str(provider.get("reference")).strip()):
            fail(
                "terraform_provider.reference must be <hostname>/<namespace>/<type>",
                failures,
            )
        validate_terraform_packages(provider, release_candidate_text, failures)
        require_https(
            "terraform_provider.checksum_manifest_url",
            provider.get("checksum_manifest_url"),
            failures,
        )
        checksum_url = provider.get("checksum_manifest_url")
        if isinstance(checksum_url, str) and not identifies_release(
            checksum_url, release_candidate_text
        ):
            fail(
                "terraform_provider.checksum_manifest_url must identify the release candidate",
                failures,
            )
        checksum_digest = provider.get("checksum_manifest_sha256")
        if not isinstance(checksum_digest, str) or re.fullmatch(
            r"[a-f0-9]{64}", checksum_digest
        ) is None:
            fail("terraform_provider.checksum_manifest_sha256 is invalid", failures)
        signature_url = provider.get("signature_url")
        require_https("terraform_provider.signature_url", signature_url, failures)
        if isinstance(signature_url, str) and not identifies_release(
            signature_url, release_candidate_text
        ):
            fail(
                "terraform_provider.signature_url must identify the release candidate",
                failures,
            )
        certificate_url = provider.get("certificate_url")
        provenance_url = provider.get("provenance_url")
        for field, value in (
            ("certificate_url", certificate_url),
            ("provenance_url", provenance_url),
        ):
            require_https(f"terraform_provider.{field}", value, failures)
            if isinstance(value, str) and not identifies_release(
                value, release_candidate_text
            ):
                fail(
                    f"terraform_provider.{field} must identify the release candidate",
                    failures,
                )
        validate_signature_identity(
            "terraform_provider.signature_identity",
            provider.get("signature_identity"),
            "streamlinelabs/terraform-provider-streamline",
            "release.yml",
            release_candidate_text,
            failures,
        )
        if provider.get("oidc_issuer") != OIDC_ISSUER:
            fail(f"terraform_provider.oidc_issuer must be {OIDC_ISSUER}", failures)

    if "sdk_packages" in required_for_tracks:
        supported_sdks = manifest.get("supported_sdks")
        if not isinstance(supported_sdks, list) or not supported_sdks:
            fail("supported_sdks is required when the sdk track is enabled", failures)
        elif not all(isinstance(sdk, str) for sdk in supported_sdks):
            fail("supported_sdks entries must be strings", failures)
        elif len(supported_sdks) != len(set(supported_sdks)):
            fail("supported_sdks must not contain duplicates", failures)
        elif set(supported_sdks) - ALLOWED_SDKS:
            fail(
                f"supported_sdks contains unknown SDKs: "
                f"{sorted(set(supported_sdks) - ALLOWED_SDKS)}",
                failures,
            )
        sdk_packages = artifact_objects["sdk_packages"]
        if sdk_packages.get("status") != "published":
            fail("sdk_packages.status must be published before testing", failures)
        items = sdk_packages.get("items")
        if not isinstance(items, list):
            fail("sdk_packages.items must be a list", failures)
        else:
            packaged_sdks: set[str] = set()
            duplicate_sdks: set[str] = set()
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    fail(f"sdk_packages.items[{index}] must be an object", failures)
                    continue
                sdk = item.get("sdk")
                if isinstance(sdk, str):
                    if sdk in packaged_sdks:
                        duplicate_sdks.add(sdk)
                    packaged_sdks.add(sdk)
                    if sdk not in ALLOWED_SDKS:
                        fail(f"sdk_packages.items[{index}].sdk is unknown", failures)
                if item.get("version") != release_candidate_text:
                    fail(f"sdk_packages.items[{index}].version must match release_candidate", failures)
                package_url = item.get("url")
                require_https(f"sdk_packages.items[{index}].url", package_url, failures)
                if isinstance(package_url, str) and not identifies_release(
                    package_url, release_candidate_text
                ):
                    fail(
                        f"sdk_packages.items[{index}].url must identify the release candidate",
                        failures,
                    )
                if not isinstance(item.get("sha256"), str) or re.fullmatch(
                    r"[a-f0-9]{64}", item["sha256"]
                ) is None:
                    fail(f"sdk_packages.items[{index}].sha256 is invalid", failures)
                for field in ("signature_url", "certificate_url", "provenance_url"):
                    field_value = item.get(field)
                    require_https(
                        f"sdk_packages.items[{index}].{field}", field_value, failures
                    )
                    if isinstance(field_value, str) and not identifies_release(
                        field_value, release_candidate_text
                    ):
                        fail(
                            f"sdk_packages.items[{index}].{field} must identify "
                            "the release candidate",
                            failures,
                        )
                if isinstance(sdk, str) and sdk in SDK_SIGNERS:
                    repository, workflow = SDK_SIGNERS[sdk]
                    validate_signature_identity(
                        f"sdk_packages.items[{index}].signature_identity",
                        item.get("signature_identity"),
                        repository,
                        workflow,
                        release_candidate_text,
                        failures,
                    )
                if item.get("oidc_issuer") != OIDC_ISSUER:
                    fail(
                        f"sdk_packages.items[{index}].oidc_issuer must be "
                        f"{OIDC_ISSUER}",
                        failures,
                    )
            if isinstance(supported_sdks, list) and all(
                isinstance(sdk, str) for sdk in supported_sdks
            ):
                if duplicate_sdks:
                    fail(f"sdk_packages contains duplicate SDKs: {sorted(duplicate_sdks)}", failures)
                supported_set = set(supported_sdks)
                if packaged_sdks != supported_set:
                    fail(
                        "sdk_packages SDKs must exactly match supported_sdks "
                        f"(packages={sorted(packaged_sdks)}, "
                        f"supported={sorted(supported_set)})",
                        failures,
                    )

    if "kubernetes_bundle" in required_for_tracks:
        bundle = artifact_objects["kubernetes_bundle"]
        if bundle.get("status") != "published":
            fail("kubernetes_bundle.status must be published before testing", failures)
        for field in ("helm_chart", "operator_image"):
            item = bundle.get(field)
            if not isinstance(item, dict):
                fail(f"kubernetes_bundle.{field} must be an object", failures)
                continue
            if item.get("version") != release_candidate_text:
                fail(f"kubernetes_bundle.{field}.version must match release_candidate", failures)
            if not item.get("reference"):
                fail(f"kubernetes_bundle.{field}.reference is required", failures)
            if not isinstance(item.get("digest"), str) or re.fullmatch(
                r"sha256:[a-f0-9]{64}", item["digest"]
            ) is None:
                fail(f"kubernetes_bundle.{field}.digest is invalid", failures)
            repository, workflow = (
                ("streamlinelabs/streamline-deploy", "release.yml")
                if field == "helm_chart"
                else ("streamlinelabs/streamline-operator", "release.yml")
            )
            validate_signature_identity(
                f"kubernetes_bundle.{field}.signature_identity",
                item.get("signature_identity"),
                repository,
                workflow,
                release_candidate_text,
                failures,
            )
            if item.get("oidc_issuer") != OIDC_ISSUER:
                fail(
                    f"kubernetes_bundle.{field}.oidc_issuer must be {OIDC_ISSUER}",
                    failures,
                )
            require_https(
                f"kubernetes_bundle.{field}.provenance_url",
                item.get("provenance_url"),
                failures,
            )
            provenance_url = item.get("provenance_url")
            if isinstance(provenance_url, str) and not identifies_release(
                provenance_url, release_candidate_text
            ):
                fail(
                    f"kubernetes_bundle.{field}.provenance_url must identify "
                    "the release candidate",
                    failures,
                )

    if "documentation" in required_for_tracks:
        documentation = artifact_objects["documentation"]
        if documentation.get("status") != "published":
            fail("documentation.status must be published before testing", failures)
        require_https("documentation.url", documentation.get("url"), failures)
        documentation_sha = documentation.get("commit_sha")
        if not isinstance(documentation_sha, str) or re.fullmatch(
            r"[a-f0-9]{40}", documentation_sha
        ) is None:
            fail("documentation.commit_sha must be a full Git SHA", failures)
        source_url = documentation.get("source_url")
        expected_source = (
            f"https://github.com/streamlinelabs/streamline-docs/tree/"
            f"{documentation_sha}"
        )
        if not isinstance(source_url, str) or source_url.lower() != expected_source.lower():
            fail(
                "documentation.source_url must be the immutable streamline-docs "
                "tree URL for documentation.commit_sha",
                failures,
            )

    if "upgrade" in required_for_tracks:
        upgrade = artifact_objects["upgrade"]
        if upgrade.get("status") != "published":
            fail("upgrade.status must be published before testing", failures)
        previous_version = upgrade.get("previous_version")
        if not isinstance(previous_version, str) or previous_version == release_candidate_text:
            fail("upgrade.previous_version must identify a different release", failures)
        require_https("upgrade.instructions_url", upgrade.get("instructions_url"), failures)
        if not isinstance(upgrade.get("rollback_supported"), bool):
            fail("upgrade.rollback_supported must be boolean", failures)

    if "cloud_environment" in required_for_tracks:
        cloud = artifact_objects["cloud_environment"]
        if cloud.get("status") != "published":
            fail("cloud_environment.status must be published before testing", failures)
        if not cloud.get("environment_reference"):
            fail("cloud_environment.environment_reference is required", failures)
        require_https("cloud_environment.instructions_url", cloud.get("instructions_url"), failures)


def form_ids(path: Path, failures: list[str]) -> tuple[set[str], str]:
    if not path.is_file():
        fail(f"missing issue form: {path.relative_to(ROOT)}", failures)
        return set(), ""
    content = path.read_text(encoding="utf-8")
    ids = set(re.findall(r"^\s+id:\s*([a-z0-9_]+)\s*$", content, re.M))
    return ids, content


def validate_issue_forms(
    failures: list[str], scenario_ids: set[str], program_status: str | None
) -> None:
    issue_dir = ROOT / ".github" / "ISSUE_TEMPLATE"
    legacy_dir = ROOT / "ISSUE_TEMPLATE"
    if legacy_dir.is_dir() and any(legacy_dir.glob("*.yml")):
        fail("issue forms must live in .github/ISSUE_TEMPLATE, not ISSUE_TEMPLATE", failures)

    report_source = TESTING / "forms" / "release_candidate_test.yml"
    report_ids, report_content = form_ids(report_source, failures)
    missing = REQUIRED_FORM_IDS - report_ids
    if missing:
        fail(f"release candidate issue form missing IDs: {sorted(missing)}", failures)
    if "SECURITY.md" not in report_content:
        fail("release candidate issue form must link private security reporting", failures)
    if scenario_ids and "TESTING/SCENARIOS.md" not in report_content:
        fail("release candidate issue form must reference scenario definitions", failures)

    active_report = issue_dir / "release_candidate_test.yml"
    if program_status == "ready":
        if not active_report.is_file():
            fail(
                "ready tester program must publish the release candidate report form",
                failures,
            )
        else:
            active_content = read_text(active_report, failures)
            if active_content is not None and active_content != report_content:
                fail("active release candidate report form is out of sync", failures)
    elif program_status in {"blocked", "closed"}:
        if active_report.exists():
            fail(
                f"release candidate report form must be hidden while status is "
                f"{program_status}",
                failures,
            )
    else:
        # Never pass the publication gate on an undetermined program status.
        fail(
            "cannot determine repository program_status; refusing to accept the "
            "release candidate report form state",
            failures,
        )

    interest_ids, _ = form_ids(issue_dir / "tester_interest.yml", failures)
    missing_interest = REQUIRED_INTEREST_IDS - interest_ids
    if missing_interest:
        fail(f"tester interest form missing IDs: {sorted(missing_interest)}", failures)

    labels_script = read_text(ROOT / "scripts" / "apply-labels.sh", failures)
    if labels_script is None:
        return
    for label in ("testing", "beta-feedback", "severity: s0", "severity: s1"):
        if f'"{label}|' not in labels_script:
            fail(f"scripts/apply-labels.sh is missing tester label {label!r}", failures)


def repository_program_status(failures: list[str]) -> str | None:
    """Read the repository manifest status used to gate issue-form publication.

    This is intentionally independent of ``--manifest`` so that validating a
    candidate manifest can never skip the published-form invariants.
    """
    path = TESTING / "release-candidate.json"
    content = read_text(path, failures)
    if content is None:
        return None
    try:
        manifest = json.loads(content)
    except json.JSONDecodeError as error:
        fail(f"invalid TESTING/release-candidate.json: {error}", failures)
        return None
    if not isinstance(manifest, dict):
        fail("release candidate manifest must be a JSON object", failures)
        return None
    status = manifest.get("program_status")
    if status not in VALID_PROGRAM_STATUSES:
        fail(
            "TESTING/release-candidate.json program_status must be blocked, "
            "ready, or closed",
            failures,
        )
        return None
    return status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        type=Path,
        default=TESTING / "release-candidate.json",
        help="Release candidate manifest to validate",
    )
    parser.add_argument(
        "--verify-github-owners",
        action="store_true",
        help="Verify triage owners exist and have triage-or-higher access",
    )
    args = parser.parse_args()

    failures: list[str] = []
    scenario_ids = validate_docs(failures)
    validate_manifest(args.manifest.resolve(), failures, args.verify_github_owners)
    program_status = repository_program_status(failures)
    validate_issue_forms(failures, scenario_ids, program_status)

    profile = read_text(ROOT / "profile" / "README.md", failures)
    if profile is not None:
        for required_link in (
            "TESTING/README.md",
            "TESTING/release-candidate.json",
            "issues/new/choose",
        ):
            if required_link not in profile:
                fail(f"profile/README.md is missing tester link {required_link!r}", failures)

    if failures:
        print("Tester program validation failed:", file=sys.stderr)
        for message in failures:
            print(f"  - {message}", file=sys.stderr)
        return 1

    print(
        f"Tester program validation passed "
        f"({len(scenario_ids)} scenarios, status manifest valid)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
