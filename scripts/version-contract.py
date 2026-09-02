#!/usr/bin/env python3
"""Shared version authority and synchronization contract for the org workspace."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_WORKSPACE = SCRIPT_DIR.parents[1]
SEMVER_RE = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)


@dataclass(frozen=True)
class Authority:
    repo: str
    kind: str
    path: str


AUTHORITIES: tuple[Authority, ...] = (
    Authority("streamline", "cargo", "streamline/Cargo.toml"),
    Authority("streamline-rust-sdk", "cargo", "streamline-rust-sdk/Cargo.toml"),
    Authority("streamline-wasm-sdk", "cargo", "streamline-wasm-sdk/Cargo.toml"),
    Authority("streamline-browser-sdk", "npm", "streamline-browser-sdk/package.json"),
    Authority("streamline-operator", "cargo", "streamline-operator/Cargo.toml"),
    Authority(
        "streamline-cloud",
        "cargo",
        "streamline-cloud/control-plane/Cargo.toml",
    ),
    Authority("streamline-marketplace", "cargo", "streamline-marketplace/Cargo.toml"),
    Authority("streamline-node-sdk", "npm", "streamline-node-sdk/package.json"),
    Authority("streamline-vscode", "npm", "streamline-vscode/package.json"),
    Authority("streamline-desktop", "npm", "streamline-desktop/package.json"),
    Authority("streamline-docs", "npm", "streamline-docs/package.json"),
    Authority("streamline-python-sdk", "pyproject", "streamline-python-sdk/pyproject.toml"),
    Authority("streamline-java-sdk", "pom", "streamline-java-sdk/pom.xml"),
    Authority("streamline-go-sdk", "go", "streamline-go-sdk/streamline/version.go"),
    Authority(
        "streamline-dotnet-sdk",
        "dotnet",
        "streamline-dotnet-sdk/Directory.Build.props",
    ),
    Authority("streamline-kotlin-sdk", "gradle", "streamline-kotlin-sdk/build.gradle.kts"),
    Authority(
        "streamline-swift-sdk",
        "swift",
        "streamline-swift-sdk/Sources/StreamlineSDK/Configuration.swift",
    ),
    Authority(
        "streamline-deploy-helm",
        "helm",
        "streamline-deploy/helm/streamline/Chart.yaml",
    ),
    Authority("homebrew-tap", "homebrew", "homebrew-tap/streamline.rb"),
    Authority(
        "terraform-provider-streamline",
        "terraform",
        "terraform-provider-streamline/main.go",
    ),
)


def section_version(text: str, section: str) -> str | None:
    match = re.search(
        rf"(?ms)^\[{re.escape(section)}\]\s*"
        rf"(?:(?!^\[).)*?^version\s*=\s*\"([^\"]+)\"",
        text,
    )
    return match.group(1) if match else None


def direct_xml_version(text: str, element: str) -> str | None:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    namespace = ""
    if root.tag.startswith("{"):
        namespace = root.tag.partition("}")[0] + "}"
    found = root.find(f"./{namespace}{element}")
    if found is None or found.text is None:
        return None
    return found.text.strip()


def extract_version(kind: str, text: str) -> str | None:
    if kind == "cargo":
        return section_version(text, "package") or section_version(
            text, "workspace.package"
        )
    if kind == "npm":
        try:
            value = json.loads(text).get("version")
        except json.JSONDecodeError:
            return None
        return value if isinstance(value, str) else None
    if kind == "pyproject":
        try:
            value = tomllib.loads(text).get("project", {}).get("version")
        except (tomllib.TOMLDecodeError, AttributeError):
            return None
        return value if isinstance(value, str) else None
    if kind == "pom":
        return direct_xml_version(text, "version")
    if kind == "dotnet":
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return None
        found = root.find(".//StreamlinePackageVersion")
        if found is None or found.text is None:
            return None
        return found.text.strip()
    if kind == "helm":
        match = re.search(r"(?m)^version:\s*([^\s#]+)", text)
        return match.group(1) if match else None
    if kind == "homebrew":
        versions = set(
            re.findall(r"releases/download/v([0-9]+\.[0-9]+\.[0-9]+)", text)
        )
        versions.update(
            re.findall(r"Target release: v([0-9]+\.[0-9]+\.[0-9]+)", text)
        )
        return versions.pop() if len(versions) == 1 else None
    if kind == "gradle":
        match = re.search(r'(?m)^\s*version\s*=\s*"([^"]+)"', text)
        return match.group(1) if match else None
    if kind == "swift":
        match = re.search(r'streamlineSDKVersion\s*=\s*"([^"]+)"', text)
        return match.group(1) if match else None
    if kind == "go":
        match = re.search(r'(?m)^const Version = "([^"]+)"', text)
        return match.group(1) if match else None
    if kind == "terraform":
        match = re.search(r'(?m)^\s*version\s+(?:string\s+)?=\s*"([^"]+)"', text)
        return match.group(1) if match else None
    raise ValueError(f"unknown version extractor kind: {kind}")


@dataclass
class CheckResult:
    expected: str
    rows: list[tuple[str, str, str]]
    drift: int
    missing: int
    source_error: str | None = None

    @property
    def exit_code(self) -> int:
        if self.source_error is not None:
            return 2
        return 1 if self.drift or self.missing else 0


def check_workspace(
    workspace: Path,
    expected: str | None = None,
    overrides: dict[str, str] | None = None,
) -> CheckResult:
    overrides = overrides or {}
    source = AUTHORITIES[0]
    source_path = workspace / source.path
    if source.path in overrides:
        source_text = overrides[source.path]
    elif source_path.is_file():
        source_text = source_path.read_text(encoding="utf-8")
    else:
        return CheckResult(
            expected or "",
            [],
            0,
            1,
            f"could not read version from {source.path}",
        )
    source_version = extract_version(source.kind, source_text)
    if not source_version:
        return CheckResult(
            expected or "",
            [],
            1,
            0,
            f"could not read version from {source.path}",
        )
    expected = expected or source_version

    rows: list[tuple[str, str, str]] = []
    drift = 0
    missing = 0
    for authority in AUTHORITIES:
        path = workspace / authority.path
        if authority.path in overrides:
            text = overrides[authority.path]
        elif path.is_file():
            text = path.read_text(encoding="utf-8")
        else:
            rows.append((authority.repo, "MISSING", authority.path))
            missing += 1
            continue
        version = extract_version(authority.kind, text)
        if not version:
            rows.append((authority.repo, "UNREADABLE", authority.path))
            drift += 1
        elif version == expected:
            rows.append((authority.repo, version, "OK"))
        else:
            rows.append((authority.repo, version, "DRIFT"))
            drift += 1
    return CheckResult(expected, rows, drift, missing)


def render_check(result: CheckResult, as_json: bool) -> None:
    if result.source_error is not None:
        print(f"error: {result.source_error}", file=sys.stderr)
        return
    if as_json:
        print(
            json.dumps(
                {
                    "expected": result.expected,
                    "drift": result.drift,
                    "missing": result.missing,
                    "items": [
                        {"repo": repo, "version": version, "status": status}
                        for repo, version, status in result.rows
                    ],
                },
                indent=2,
            )
        )
        return

    print(f"{'REPO':35} {'VERSION':12} STATUS")
    print(f"{'----':35} {'-------':12} ------")
    for repo, version, status in result.rows:
        print(f"{repo:35} {version:12} {status}")
    print()
    print(f"Expected version: {result.expected}  (source: streamline/Cargo.toml)")
    if result.drift or result.missing:
        print(f"✗ drift={result.drift} missing={result.missing}")
    else:
        print("✓ all repos in lockstep")


Transform = Callable[[str, str], str]


@dataclass(frozen=True)
class SyncTarget:
    path: str
    transform: Transform
    description: str
    required: bool = True


def regex_transform(
    rules: Iterable[tuple[str, str, str, int]],
) -> Transform:
    compiled = [
        (label, re.compile(pattern, re.MULTILINE | re.DOTALL), replacement, count)
        for label, pattern, replacement, count in rules
    ]

    def transform(text: str, version: str) -> str:
        current = text
        for label, pattern, replacement, expected_count in compiled:
            rendered = replacement.replace("@VERSION@", version)
            current, count = pattern.subn(rendered, current)
            if count != expected_count:
                raise ValueError(
                    f"{label}: expected {expected_count} match(es), found {count}"
                )
        return current

    return transform


def toml_section_transform(section: str) -> Transform:
    return regex_transform(
        (
            (
                f"[{section}] version",
                rf'(^\[{re.escape(section)}\]\s*(?:(?!^\[).)*?^version\s*=\s*")[^"]+(")',
                r"\g<1>@VERSION@\g<2>",
                1,
            ),
        )
    )


def package_lock_transform(text: str, version: str) -> str:
    return regex_transform(
        (
            (
                "package-lock top-level version",
                r'(^  "version": ")[^"]+(")',
                r"\g<1>@VERSION@\g<2>",
                1,
            ),
            (
                "package-lock root package version",
                r'("packages":\s*\{\s*"":\s*\{(?:(?!^\s{4}"[^"]+":\s*\{).)*?'
                r'^\s{6}"version": ")[^"]+(")',
                r"\g<1>@VERSION@\g<2>",
                1,
            ),
        )
    )(text, version)


def cargo_lock_transform(names: tuple[str, ...]) -> Transform:
    wanted = set(names)

    def transform(text: str, version: str) -> str:
        chunks = re.split(r"(\n\n+)", text)
        found = {name: 0 for name in names}
        for index in range(0, len(chunks), 2):
            chunk = chunks[index]
            name_match = re.search(r'(?m)^name = "([^"]+)"$', chunk)
            if name_match is None or name_match.group(1) not in wanted:
                continue
            if re.search(r"(?m)^source = ", chunk):
                continue
            name = name_match.group(1)
            chunk, count = re.subn(
                r'(?m)^(version = ")[^"]+(")$',
                rf"\g<1>{version}\g<2>",
                chunk,
                count=1,
            )
            if count != 1:
                raise ValueError(f"Cargo.lock package {name}: version field missing")
            chunks[index] = chunk
            found[name] += 1
        problems = [f"{name}={count}" for name, count in found.items() if count != 1]
        if problems:
            raise ValueError(
                "Cargo.lock expected exactly one local package block for "
                + ", ".join(problems)
            )
        return "".join(chunks)

    return transform


def homebrew_target_transform(text: str, version: str) -> str:
    # A released formula contains immutable verified URLs and hashes. Refuse to
    # retarget those bytes: only the disabled/pre-artifact formula is syncable.
    if re.search(r"(?m)^\s*url\s+\".*releases/download/", text):
        raise ValueError(
            "Homebrew formula already contains verified release URLs; "
            "use scripts/update-formula.sh with real artifacts instead"
        )
    return regex_transform(
        (
            (
                "Homebrew target release comment",
                r"(Target release: v)[0-9]+\.[0-9]+\.[0-9]+",
                r"\g<1>@VERSION@",
                1,
            ),
            (
                "Homebrew updater commands",
                r"(\./scripts/update-formula\.sh )[0-9]+\.[0-9]+\.[0-9]+",
                r"\g<1>@VERSION@",
                2,
            ),
            (
                "Homebrew archive instruction",
                r"(publish the v)[0-9]+\.[0-9]+\.[0-9]+( archives)",
                r"\g<1>@VERSION@\g<2>",
                1,
            ),
        )
    )(text, version)


def node_testcontainers_manifest_transform(text: str, version: str) -> str:
    return regex_transform(
        (
            (
                "Node Testcontainers SDK peer",
                r'("@streamlinelabs/sdk": ">=)[^"]+(")',
                r"\g<1>@VERSION@\g<2>",
                1,
            ),
        )
    )(text, version)


def node_lock_transform(text: str, version: str) -> str:
    current = package_lock_transform(text, version)
    return node_testcontainers_manifest_transform(current, version)


def dominant_release_literal_transform(expected_count: int) -> Transform:
    """Replace the unique dominant X.Y.Z literal while preserving old fixtures."""
    token = re.compile(
        r"(?<![0-9.])"
        r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
        r"(?![0-9.])"
    )

    def transform(text: str, version: str) -> str:
        counts: dict[str, int] = {}
        for match in token.finditer(text):
            value = match.group(0)
            counts[value] = counts.get(value, 0) + 1
        if not counts:
            raise ValueError("no release-version literal found")
        highest = max(counts.values())
        candidates = [value for value, count in counts.items() if count == highest]
        if len(candidates) != 1 or highest != expected_count:
            raise ValueError(
                "expected one dominant release literal with "
                f"{expected_count} occurrence(s), found {counts}"
            )
        current = candidates[0]
        pattern = re.compile(
            rf"(?<![0-9.]){re.escape(current)}(?![0-9.])"
        )
        updated, count = pattern.subn(version, text)
        if count != expected_count:
            raise ValueError(
                f"expected to replace {expected_count} {current} literal(s), found {count}"
            )
        return updated

    return transform


SYNC_TARGETS: tuple[SyncTarget, ...] = (
    SyncTarget(
        "streamline/Cargo.toml",
        regex_transform(
            (
                (
                    "core [package] version",
                    r'(^\[package\]\s*(?:(?!^\[).)*?^version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
                (
                    "core serde-wincode dependency",
                    r'(^serde-wincode\s*=\s*\{[^\n]*version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
                (
                    "core analytics dependency",
                    r'(^streamline-analytics\s*=\s*\{[^\n]*version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
                (
                    "core WASM dependency",
                    r'(^streamline-wasm\s*=\s*\{[^\n]*version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "core package and path/registry constraints",
    ),
    SyncTarget(
        "streamline/crates/streamline-serde-wincode/Cargo.toml",
        toml_section_transform("package"),
        "serde-wincode crate",
    ),
    SyncTarget(
        "streamline/crates/streamline-wasm/Cargo.toml",
        toml_section_transform("package"),
        "core WASM crate",
    ),
    SyncTarget(
        "streamline/crates/streamline-analytics/Cargo.toml",
        toml_section_transform("package"),
        "analytics crate",
    ),
    SyncTarget(
        "streamline/Cargo.lock",
        cargo_lock_transform(
            (
                "streamline",
                "streamline-serde-wincode",
                "streamline-wasm",
                "streamline-analytics",
            )
        ),
        "core Cargo lock",
    ),
    SyncTarget(
        "streamline/contrib/grafana-datasource/package.json",
        regex_transform(
            (
                (
                    "Grafana package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Grafana datasource package",
    ),
    SyncTarget(
        "streamline/contrib/grafana-datasource/plugin.json",
        regex_transform(
            (
                (
                    "Grafana plugin version",
                    r'(^    "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Grafana datasource plugin",
    ),
    SyncTarget(
        "streamline/openapi/streamline-api-v1.yaml",
        regex_transform(
            (
                (
                    "core OpenAPI version",
                    r'(^  version:\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "core OpenAPI metadata",
    ),
    SyncTarget(
        "streamline/.github/workflows/cross-sdk-integration.yml",
        dominant_release_literal_transform(8),
        "core cross-SDK compatibility report versions",
    ),
    SyncTarget(
        "streamline-rust-sdk/Cargo.toml",
        toml_section_transform("package"),
        "Rust SDK package",
    ),
    SyncTarget(
        "streamline-rust-sdk/Cargo.lock",
        cargo_lock_transform(("streamline-client",)),
        "Rust SDK Cargo lock",
    ),
    SyncTarget(
        "streamline-rust-sdk/testcontainers/Cargo.lock",
        cargo_lock_transform(("streamline-client",)),
        "Rust Testcontainers path lock",
    ),
    SyncTarget(
        "streamline-wasm-sdk/Cargo.toml",
        toml_section_transform("package"),
        "WASM SDK Cargo package",
    ),
    SyncTarget(
        "streamline-wasm-sdk/package.json",
        regex_transform(
            (
                (
                    "WASM SDK npm version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "WASM SDK npm package",
    ),
    SyncTarget(
        "streamline-wasm-sdk/Cargo.lock",
        cargo_lock_transform(("streamline-wasm-sdk",)),
        "WASM SDK local Cargo lock",
        required=False,
    ),
    SyncTarget(
        "streamline-browser-sdk/package.json",
        regex_transform(
            (
                (
                    "Browser SDK package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Browser SDK package",
    ),
    SyncTarget(
        "streamline-browser-sdk/package-lock.json",
        package_lock_transform,
        "Browser SDK package lock",
    ),
    SyncTarget(
        "streamline-operator/Cargo.toml",
        toml_section_transform("package"),
        "operator package",
    ),
    SyncTarget(
        "streamline-operator/Cargo.lock",
        cargo_lock_transform(("streamline-operator",)),
        "operator Cargo lock",
    ),
    SyncTarget(
        "streamline-cloud/control-plane/Cargo.toml",
        toml_section_transform("package"),
        "cloud control-plane package",
    ),
    SyncTarget(
        "streamline-cloud/control-plane/Cargo.lock",
        cargo_lock_transform(("streamline-cloud-control-plane",)),
        "cloud control-plane Cargo lock",
    ),
    SyncTarget(
        "streamline-cloud/dashboard/package.json",
        regex_transform(
            (
                (
                    "cloud dashboard package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "cloud dashboard package",
    ),
    SyncTarget(
        "streamline-cloud/dashboard/package-lock.json",
        package_lock_transform,
        "cloud dashboard package lock",
    ),
    SyncTarget(
        "streamline-cloud/control-plane/src/main.rs",
        dominant_release_literal_transform(22),
        "cloud control-plane active runtime/test versions",
    ),
    SyncTarget(
        "streamline-cloud/control-plane/src/models.rs",
        dominant_release_literal_transform(4),
        "cloud model defaults and active tests",
    ),
    SyncTarget(
        "streamline-cloud/api/openapi.yaml",
        dominant_release_literal_transform(3),
        "cloud OpenAPI current version fields",
    ),
    SyncTarget(
        "streamline-cloud/dashboard/src/App.tsx",
        dominant_release_literal_transform(1),
        "cloud dashboard current version label",
    ),
    SyncTarget(
        "streamline-marketplace/Cargo.toml",
        toml_section_transform("workspace.package"),
        "marketplace workspace",
    ),
    SyncTarget(
        "streamline-marketplace/Cargo.lock",
        cargo_lock_transform(
            (
                "field-router",
                "json-filter",
                "pii-redactor",
                "schema-validator",
                "streamline-marketplace-cli",
                "streamline-marketplace-registry",
                "timestamp-enricher",
            )
        ),
        "marketplace Cargo lock",
    ),
    SyncTarget(
        "streamline-node-sdk/package.json",
        regex_transform(
            (
                (
                    "Node SDK package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Node SDK package",
    ),
    SyncTarget(
        "streamline-node-sdk/package-lock.json",
        node_lock_transform,
        "Node SDK package lock and Testcontainers peer",
    ),
    SyncTarget(
        "streamline-node-sdk/native/Cargo.toml",
        toml_section_transform("package"),
        "Node native crate",
    ),
    SyncTarget(
        "streamline-node-sdk/testcontainers/package.json",
        node_testcontainers_manifest_transform,
        "Node Testcontainers peer",
    ),
    SyncTarget(
        "streamline-vscode/package.json",
        regex_transform(
            (
                (
                    "VS Code package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "VS Code extension package",
    ),
    SyncTarget(
        "streamline-vscode/package-lock.json",
        package_lock_transform,
        "VS Code extension package lock",
    ),
    SyncTarget(
        "streamline-desktop/package.json",
        regex_transform(
            (
                (
                    "Desktop package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Desktop npm package",
    ),
    SyncTarget(
        "streamline-desktop/package-lock.json",
        package_lock_transform,
        "Desktop npm package lock",
    ),
    SyncTarget(
        "streamline-desktop/src-tauri/Cargo.toml",
        toml_section_transform("package"),
        "Desktop Tauri crate",
    ),
    SyncTarget(
        "streamline-desktop/src-tauri/Cargo.lock",
        cargo_lock_transform(("streamline-desktop",)),
        "Desktop Tauri Cargo lock",
    ),
    SyncTarget(
        "streamline-desktop/src-tauri/tauri.conf.json",
        regex_transform(
            (
                (
                    "Tauri configuration version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Tauri product metadata",
    ),
    SyncTarget(
        "streamline-docs/package.json",
        regex_transform(
            (
                (
                    "Docs package version",
                    r'(^  "version": ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Docs package",
    ),
    SyncTarget(
        "streamline-docs/package-lock.json",
        package_lock_transform,
        "Docs package lock",
    ),
    SyncTarget(
        "streamline-python-sdk/pyproject.toml",
        regex_transform(
            (
                (
                    "Python root project version",
                    r'(^\[project\]\s*(?:(?!^\[).)*?^version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Python root package",
    ),
    SyncTarget(
        "streamline-python-sdk/streamline_sdk/__init__.py",
        regex_transform(
            (
                (
                    "Python __version__",
                    r'(^__version__\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Python runtime version constant",
    ),
    SyncTarget(
        "streamline-python-sdk/streamline_sdk/telemetry.py",
        regex_transform(
            (
                (
                    "Python telemetry default version",
                    r'(tracer_version:\s*str\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
                (
                    "Python telemetry documentation version",
                    r'(tracer_version: Version of the instrumentation scope \(default: ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Python telemetry metadata",
    ),
    SyncTarget(
        "streamline-python-sdk/streamline_embedded/Cargo.toml",
        toml_section_transform("package"),
        "Python embedded Cargo package",
    ),
    SyncTarget(
        "streamline-python-sdk/streamline_embedded/Cargo.lock",
        cargo_lock_transform(("streamline-python-embedded",)),
        "Python embedded Cargo lock",
    ),
    SyncTarget(
        "streamline-python-sdk/streamline_embedded/pyproject.toml",
        regex_transform(
            (
                (
                    "Python embedded project version",
                    r'(^\[project\]\s*(?:(?!^\[).)*?^version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Python embedded package",
    ),
    SyncTarget(
        "streamline-java-sdk/pom.xml",
        regex_transform(
            (
                (
                    "Java reactor version",
                    r"(<artifactId>streamline-java-parent</artifactId>\s*<version>)[^<]+(</version>)",
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Java reactor version",
    ),
    SyncTarget(
        "streamline-java-sdk/streamline-client/pom.xml",
        regex_transform(
            (
                (
                    "Java client parent version",
                    r"(<artifactId>streamline-java-parent</artifactId>\s*<version>)[^<]+(</version>)",
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Java client parent",
    ),
    SyncTarget(
        "streamline-java-sdk/streamline-spring-boot-starter/pom.xml",
        regex_transform(
            (
                (
                    "Java Spring parent version",
                    r"(<artifactId>streamline-java-parent</artifactId>\s*<version>)[^<]+(</version>)",
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Java Spring parent",
    ),
    SyncTarget(
        "streamline-java-sdk/examples/pom.xml",
        regex_transform(
            (
                (
                    "Java examples parent version",
                    r"(<artifactId>streamline-java-parent</artifactId>\s*<version>)[^<]+(</version>)",
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Java examples parent",
    ),
    SyncTarget(
        "streamline-go-sdk/streamline/version.go",
        regex_transform(
            (
                (
                    "Go SDK version constant",
                    r'(^const Version = ")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Go SDK version constant",
    ),
    SyncTarget(
        "streamline-dotnet-sdk/Directory.Build.props",
        regex_transform(
            (
                (
                    ".NET central package version",
                    r"(<StreamlinePackageVersion>)[^<]+(</StreamlinePackageVersion>)",
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        ".NET central package metadata",
    ),
    SyncTarget(
        "streamline-kotlin-sdk/build.gradle.kts",
        regex_transform(
            (
                (
                    "Kotlin project version",
                    r'(^version\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Kotlin project metadata",
    ),
    SyncTarget(
        "streamline-swift-sdk/Sources/StreamlineSDK/Configuration.swift",
        regex_transform(
            (
                (
                    "Swift SDK version constant",
                    r'(streamlineSDKVersion\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Swift SDK version constant",
    ),
    SyncTarget(
        "streamline-deploy/helm/streamline/Chart.yaml",
        regex_transform(
            (
                (
                    "Helm chart version",
                    r"(^version:\s*)[^\s#]+",
                    r"\g<1>@VERSION@",
                    1,
                ),
                (
                    "Helm appVersion",
                    r'(^appVersion:\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Helm chart and application versions",
    ),
    SyncTarget(
        "streamline-deploy/Dockerfile",
        regex_transform(
            (
                (
                    "deploy image build version",
                    r"(^ARG STREAMLINE_VERSION=)[^\s]+",
                    r"\g<1>@VERSION@",
                    1,
                ),
            )
        ),
        "deploy image metadata default",
    ),
    SyncTarget(
        "homebrew-tap/streamline.rb",
        homebrew_target_transform,
        "disabled Homebrew release target",
    ),
    SyncTarget(
        "terraform-provider-streamline/main.go",
        regex_transform(
            (
                (
                    "Terraform provider build version",
                    r'(^\s*version\s+string\s*=\s*")[^"]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Terraform provider version",
    ),
    SyncTarget(
        "terraform-provider-streamline/internal/provider/provider.go",
        regex_transform(
            (
                (
                    "Terraform provider schema example constraint",
                    r'(version\s*=\s*"~>\s*)[0-9]+\.[0-9]+\.[0-9]+(")',
                    r"\g<1>@VERSION@\g<2>",
                    1,
                ),
            )
        ),
        "Terraform provider schema example",
    ),
    *(
        SyncTarget(
            path,
            regex_transform(
                (
                    (
                        f"{path} provider constraint",
                        r'(version\s*=\s*"~>\s*)[0-9]+\.[0-9]+\.[0-9]+(")',
                        r"\g<1>@VERSION@\g<2>",
                        count,
                    ),
                )
            ),
            "Terraform current provider constraint",
        )
        for path, count in (
            ("terraform-provider-streamline/docs/index.md", 2),
            ("terraform-provider-streamline/examples/basic/main.tf", 1),
            ("terraform-provider-streamline/examples/kubernetes/main.tf", 1),
            ("terraform-provider-streamline/examples/production/main.tf", 1),
        )
    ),
)

ACTIVE_RUNTIME_SYNC_TARGETS = {
    "streamline/.github/workflows/cross-sdk-integration.yml",
    "streamline-cloud/control-plane/src/main.rs",
    "streamline-cloud/control-plane/src/models.rs",
    "streamline-cloud/api/openapi.yaml",
    "streamline-cloud/dashboard/src/App.tsx",
}


def target_paths() -> set[str]:
    return {target.path for target in SYNC_TARGETS}


def validate_authority_coverage() -> None:
    missing = [
        authority.path
        for authority in AUTHORITIES
        if authority.path not in target_paths()
    ]
    if missing:
        raise RuntimeError(
            "sync target matrix does not cover authoritative files: "
            + ", ".join(missing)
        )


def atomic_write(path: Path, text: str) -> None:
    mode = path.stat().st_mode
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.version-sync.",
        delete=False,
    ) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


@dataclass
class SyncResult:
    changed: list[str]
    unchanged: list[str]
    skipped: list[str]


def sync_workspace(workspace: Path, version: str, dry_run: bool) -> SyncResult:
    if SEMVER_RE.fullmatch(version) is None:
        raise ValueError(
            f"invalid version {version!r}; expected semantic version without a leading v"
        )
    validate_authority_coverage()

    candidates: dict[str, str] = {}
    changed: list[str] = []
    unchanged: list[str] = []
    skipped: list[str] = []
    errors: list[str] = []

    for target in SYNC_TARGETS:
        path = workspace / target.path
        if not path.is_file():
            if target.required:
                errors.append(f"{target.path}: expected file is missing")
            else:
                skipped.append(target.path)
            continue
        original = path.read_text(encoding="utf-8")
        try:
            candidate = target.transform(original, version)
        except ValueError as error:
            errors.append(f"{target.path}: {error}")
            continue
        candidates[target.path] = candidate
        if candidate == original:
            unchanged.append(target.path)
        else:
            changed.append(target.path)

    if errors:
        raise ValueError("version sync preflight failed:\n  - " + "\n  - ".join(errors))

    contract = check_workspace(workspace, expected=version, overrides=candidates)
    if contract.exit_code != 0:
        details = ", ".join(
            f"{repo}={value}/{status}"
            for repo, value, status in contract.rows
            if status != "OK"
        )
        raise ValueError(
            "transformed authority matrix does not match "
            f"{version}: {details or contract.source_error}"
        )

    if not dry_run:
        for relative_path in changed:
            atomic_write(workspace / relative_path, candidates[relative_path])
    return SyncResult(changed, unchanged, skipped)


def copy_contract_fixture(source: Path, destination: Path) -> None:
    paths = target_paths() | {authority.path for authority in AUTHORITIES}
    for relative_path in sorted(paths):
        source_path = source / relative_path
        if not source_path.is_file():
            continue
        destination_path = destination / relative_path
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, destination_path)


def file_hashes(workspace: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for target in SYNC_TARGETS:
        path = workspace / target.path
        if path.is_file():
            hashes[target.path] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def check_self_test(workspace: Path) -> int:
    current = check_workspace(workspace)
    if current.exit_code != 0:
        print("version contract self-test requires a valid source workspace", file=sys.stderr)
        return 1
    cases = (
        ("Go", "streamline-go-sdk/streamline/version.go", "streamline-go-sdk"),
        (
            ".NET",
            "streamline-dotnet-sdk/Directory.Build.props",
            "streamline-dotnet-sdk",
        ),
    )
    with tempfile.TemporaryDirectory() as temporary:
        fixture = Path(temporary)
        copy_contract_fixture(workspace, fixture)
        for label, relative_path, repo in cases:
            path = fixture / relative_path
            backup = path.read_bytes()
            path.unlink()
            result = check_workspace(fixture, expected=current.expected)
            matching = [
                row
                for row in result.rows
                if row[0] == repo and row[1] == "MISSING"
            ]
            if result.exit_code != 1 or result.missing != 1 or len(matching) != 1:
                print(
                    f"{label} missing-file self-test failed: "
                    f"exit={result.exit_code} missing={result.missing} rows={matching}",
                    file=sys.stderr,
                )
                return 1
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(backup)
    print("Version lockstep self-test passed (missing Go and .NET authorities fail).")
    return 0


def sync_self_test(workspace: Path) -> int:
    current = check_workspace(workspace)
    if current.exit_code != 0:
        print("version sync self-test requires a valid source workspace", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as temporary:
        fixture = Path(temporary)
        copy_contract_fixture(workspace, fixture)
        historical = {
            "streamline/CHANGELOG.md": "## [0.3.0] - historical\n",
            "streamline-operator/docs/UPGRADING.md": "Upgrade from v0.3.0\n",
        }
        for relative_path, contents in historical.items():
            path = fixture / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")

        embedded_history = {
            "streamline-cloud/control-plane/src/main.rs": (
                "0.2.0",
                "0.3.1",
                "9.9.9",
            ),
            "streamline-cloud/api/openapi.yaml": ("3.0.3",),
        }
        embedded_history_counts = {
            relative_path: {
                literal: (fixture / relative_path)
                .read_text(encoding="utf-8")
                .count(literal)
                for literal in literals
            }
            for relative_path, literals in embedded_history.items()
        }

        current_parts = current.expected.split(".")
        if len(current_parts) != 3 or not all(part.isdigit() for part in current_parts):
            print("sync self-test requires a stable X.Y.Z workspace version", file=sys.stderr)
            return 1
        next_patch = (
            f"{current_parts[0]}.{current_parts[1]}.{int(current_parts[2]) + 1}"
        )
        before_dry_run = file_hashes(fixture)
        dry_next = sync_workspace(fixture, next_patch, dry_run=True)
        missing_runtime = ACTIVE_RUNTIME_SYNC_TARGETS - set(dry_next.changed)
        if missing_runtime:
            print(
                "next-patch dry-run missed active runtime fields: "
                + ", ".join(sorted(missing_runtime)),
                file=sys.stderr,
            )
            return 1
        if file_hashes(fixture) != before_dry_run:
            print("next-patch dry-run changed fixture bytes", file=sys.stderr)
            return 1
        for relative_path, contents in historical.items():
            if (fixture / relative_path).read_text(encoding="utf-8") != contents:
                print(
                    f"next-patch dry-run mutated historical file {relative_path}",
                    file=sys.stderr,
                )
                return 1

        first = sync_workspace(fixture, "9.8.7", dry_run=False)
        if not first.changed:
            print("sync self-test made no changes", file=sys.stderr)
            return 1
        checked = check_workspace(fixture, expected="9.8.7")
        if checked.exit_code != 0:
            print("sync self-test did not produce lockstep metadata", file=sys.stderr)
            return 1
        for relative_path, contents in historical.items():
            if (fixture / relative_path).read_text(encoding="utf-8") != contents:
                print(f"sync mutated historical file {relative_path}", file=sys.stderr)
                return 1
        for relative_path, expected_counts in embedded_history_counts.items():
            updated = (fixture / relative_path).read_text(encoding="utf-8")
            actual_counts = {
                literal: updated.count(literal) for literal in expected_counts
            }
            if actual_counts != expected_counts:
                print(
                    f"sync mutated historical/runtime fixture literals in "
                    f"{relative_path}: expected {expected_counts}, got {actual_counts}",
                    file=sys.stderr,
                )
                return 1

        stable_hashes = file_hashes(fixture)
        second = sync_workspace(fixture, "9.8.7", dry_run=False)
        if second.changed or file_hashes(fixture) != stable_hashes:
            print("sync is not idempotent", file=sys.stderr)
            return 1

        dry = sync_workspace(fixture, "9.8.8", dry_run=True)
        if not dry.changed or file_hashes(fixture) != stable_hashes:
            print("sync dry-run changed fixture bytes or planned no edits", file=sys.stderr)
            return 1

        broken = fixture / "streamline-browser-sdk/package.json"
        broken.write_text(
            re.sub(
                r'(?m)^  "version": "[^"]+",?\n',
                "",
                broken.read_text(encoding="utf-8"),
                count=1,
            ),
            encoding="utf-8",
        )
        before_failure = file_hashes(fixture)
        try:
            sync_workspace(fixture, "9.8.8", dry_run=False)
        except ValueError:
            pass
        else:
            print("sync accepted a missing expected version edit", file=sys.stderr)
            return 1
        if file_hashes(fixture) != before_failure:
            print("sync wrote files after a failed preflight", file=sys.stderr)
            return 1

    print(
        "Version sync self-test passed "
        "(full matrix, next-patch runtime coverage, dry-run, idempotence, "
        "missing-edit failure, history preserved)."
    )
    return 0


def check_command(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).resolve()
    if args.self_test:
        return check_self_test(workspace)
    result = check_workspace(workspace, expected=args.expect)
    render_check(result, args.json)
    return result.exit_code


def sync_command(args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).resolve()
    if args.test:
        return sync_self_test(workspace)
    if args.version is None:
        print("error: sync requires <version> unless --test is used", file=sys.stderr)
        return 2
    try:
        result = sync_workspace(workspace, args.version, args.dry_run)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    mode = "dry-run" if args.dry_run else "updated"
    print(f"Version sync {mode}: {args.version}")
    for path in result.changed:
        print(f"  {'would update' if args.dry_run else 'updated'}: {path}")
    for path in result.unchanged:
        print(f"  already current: {path}")
    for path in result.skipped:
        print(f"  optional file absent: {path}")
    print(
        f"Summary: changed={len(result.changed)} "
        f"unchanged={len(result.unchanged)} optional_absent={len(result.skipped)}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("check")
    check.add_argument("--expect")
    check.add_argument("--json", action="store_true")
    check.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    check.add_argument("--self-test", action="store_true")
    check.set_defaults(handler=check_command)

    sync = subparsers.add_parser("sync")
    sync.add_argument("version", nargs="?")
    sync.add_argument("--dry-run", action="store_true")
    sync.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    sync.add_argument("--test", action="store_true")
    sync.set_defaults(handler=sync_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
