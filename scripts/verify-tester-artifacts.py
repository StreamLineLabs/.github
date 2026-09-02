#!/usr/bin/env python3
"""Download and cryptographically verify artifacts for a ready tester window."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "TESTING" / "release-candidate.json"
DEFAULT_INSTALLER = ROOT.parent / "streamline-deploy" / "scripts" / "install.sh"

SUPPORTED_TRACKS = {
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

# A public launch exposes both the curl-style CLI installer and the packaged
# desktop application. Neither is launch-ready until its signed release assets
# have been downloaded and verified, even if an install.sh placeholder exists.
INSTALLER_TRACKS = {"core-cli", "desktop"}

DISABLED_INSTALLER = re.compile(
    r"(?:"
    r"\b(?:installer|installation)\s+(?:is\s+)?"
    r"(?:(?:currently|temporarily)\s+)?(?:disabled|unavailable)\b"
    r"|"
    r"\b(?:release|installer)\s+assets?\s+(?:are\s+)?"
    r"not\s+(?:yet\s+)?published\b"
    r"|"
    r"\bbinar(?:y|ies)\s+(?:are\s+)?not\s+(?:yet\s+)?published\b"
    r"|"
    r"\bcoming\s+soon\b"
    r")",
    re.IGNORECASE,
)
INSTALLER_ACTIVITY = re.compile(
    r"(?m)^[ \t]*(?:command[ \t]+)?"
    r"(?:curl|wget|gh|tar|unzip|install|cp|mv|"
    r"brew|apt-get|dnf|yum|apk|cargo|npm|pip3?)\b"
)
TOP_LEVEL_NONZERO_EXIT = re.compile(
    r"(?m)^exit[ \t]+[1-9][0-9]*[ \t]*;?[ \t]*(?:#.*)?$"
)

# Every track that requires at least one item-based artifact list. An empty list
# must never be treated as "nothing to verify" for an enabled track.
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

# Terraform provider packaging, as produced by the provider's .goreleaser.yml:
#   archive    terraform-provider-streamline_<version>_<os>_<arch>.zip
#   executable terraform-provider-streamline_v<version>[.exe]
# The Terraform Registry protocol requires exactly this layout, so a mismatch
# means the declared version is not installable no matter how well it is signed.
TERRAFORM_PROVIDER_NAME = "terraform-provider-streamline"
REQUIRED_TERRAFORM_PLATFORMS = {
    "darwin_amd64",
    "darwin_arm64",
    "linux_amd64",
    "linux_arm64",
    "windows_amd64",
}
PROVIDER_ARCHIVE = re.compile(
    rf"^{re.escape(TERRAFORM_PROVIDER_NAME)}_"
    r"(?P<version>[0-9][0-9A-Za-z.+-]*)_"
    r"(?P<os>[a-z0-9]+)_(?P<arch>[a-z0-9]+)\.zip$"
)
# `sha256sum` output: digest, one space, a binary/text marker, then the name.
CHECKSUM_LINE = re.compile(r"^(?P<digest>[a-f0-9]{64})[ \t]+[ *]?(?P<name>\S.*)$")
PROVIDER_REFERENCE = re.compile(
    r"^(?P<hostname>[a-z0-9.-]+)/(?P<namespace>[A-Za-z0-9_-]+)/(?P<type>[A-Za-z0-9_-]+)$"
)



def run(*command: str) -> None:
    subprocess.run(command, check=True)


def verify_installer_script(path: Path) -> None:
    """Reject missing, inert, syntactically invalid, or deliberately disabled installers.

    This is intentionally a static check: a release gate must never execute an
    installer merely to discover whether it is live. Published artifacts are
    verified separately by the required ``core-cli`` and ``desktop`` tracks.
    """
    if not path.is_file():
        raise ValueError(f"installer script is missing: {path}")
    if not os.access(path, os.X_OK):
        raise ValueError(f"installer script is not executable: {path}")

    try:
        content = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ValueError(f"installer script could not be read: {path}: {error}") from None

    bash = shutil.which("bash")
    if bash is None:
        raise ValueError("bash is required to validate the installer script")
    syntax = subprocess.run(
        [bash, "-n", str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    if syntax.returncode != 0:
        detail = (syntax.stderr or syntax.stdout).strip()
        raise ValueError(f"installer script has invalid shell syntax: {detail}")

    # Comments may document the old disabled state, so inspect executable text
    # only. A placeholder normally prints its blocker and exits; an active
    # installer must contain an actual fetch, unpack, or installation action.
    executable_lines = [
        line.rstrip()
        for line in content.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    code = "\n".join(line.strip() for line in executable_lines)
    shell = "\n".join(executable_lines)
    if not code:
        raise ValueError("installer script contains no executable commands")
    if DISABLED_INSTALLER.search(code):
        raise ValueError("installer script explicitly reports that installation is disabled")

    activity = INSTALLER_ACTIVITY.search(shell)
    if activity is None:
        raise ValueError(
            "installer script contains no download, unpack, or installation action"
        )
    top_level_exit = TOP_LEVEL_NONZERO_EXIT.search(shell)
    if top_level_exit is not None and top_level_exit.start() < activity.start():
        raise ValueError(
            "installer script exits with failure before its first installation action"
        )


def require_https(url: object, label: str) -> str:
    """Reject any non-HTTPS location before it is fetched or trusted."""
    if not isinstance(url, str) or urlparse(url).scheme != "https":
        raise ValueError(f"{label}: expected an HTTPS URL, got {url!r}")
    return url


def download(url: str, destination: Path) -> None:
    require_https(url, "download")
    with urlopen(url, timeout=60) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)


def source_repository(identity: str) -> str:
    match = re.match(r"https://github\.com/([^/]+/[^/]+)/\.github/workflows/", identity)
    if not match:
        raise ValueError(f"cannot derive source repository from {identity!r}")
    return match.group(1)


def sha256_file(path: Path) -> str:
    """Return the lowercase SHA-256 of a file, streamed to bound memory."""
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_blob(
    item: dict[str, str],
    release_candidate: str,
    directory: Path,
    label: str,
) -> Path:
    """Verify one signed blob and return the path it was downloaded to."""
    if not isinstance(item, dict):
        raise ValueError(f"{label}: manifest entry must be an object")
    for field in (
        "url",
        "sha256",
        "signature_url",
        "certificate_url",
        "provenance_url",
        "signature_identity",
        "oidc_issuer",
    ):
        if not item.get(field):
            raise ValueError(f"{label}: {field} is required")
    artifact = directory / f"{label}-{Path(urlparse(item['url']).path).name}"
    signature = directory / f"{label}.sig"
    certificate = directory / f"{label}.pem"
    provenance = directory / f"{label}.intoto.jsonl"
    download(item["url"], artifact)
    download(item["signature_url"], signature)
    download(item["certificate_url"], certificate)
    download(item["provenance_url"], provenance)

    if sha256_file(artifact) != item["sha256"]:
        raise ValueError(f"{label}: SHA-256 mismatch")

    run(
        "cosign",
        "verify-blob",
        "--certificate",
        str(certificate),
        "--signature",
        str(signature),
        "--certificate-identity",
        item["signature_identity"],
        "--certificate-oidc-issuer",
        item["oidc_issuer"],
        str(artifact),
    )
    repository = source_repository(item["signature_identity"])
    run(
        "slsa-verifier",
        "verify-artifact",
        "--provenance-path",
        str(provenance),
        "--source-uri",
        f"github.com/{repository}",
        "--source-tag",
        f"v{release_candidate}",
        str(artifact),
    )
    return artifact


def parse_checksum_manifest(path: Path) -> dict[str, str]:
    """Parse a verified ``SHA256SUMS`` file into ``{filename: digest}``.

    The file has already been signature- and provenance-verified by the caller,
    which is what makes its contents trustworthy. Any line that is not a
    well-formed checksum entry is a hard error: silently skipping malformed
    lines would let a truncated or tampered manifest verify fewer packages than
    the release actually contains.
    """
    checksums: dict[str, str] = {}
    for number, raw in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw.strip()
        if not line:
            continue
        match = CHECKSUM_LINE.match(line)
        if not match:
            raise ValueError(
                f"terraform checksum manifest: line {number} is not a SHA-256 "
                f"entry: {raw!r}"
            )
        name = Path(match.group("name")).name
        digest = match.group("digest")
        if checksums.setdefault(name, digest) != digest:
            raise ValueError(
                f"terraform checksum manifest: conflicting digests for {name!r}"
            )
    if not checksums:
        raise ValueError("terraform checksum manifest: no checksum entries found")
    return checksums


def provider_coordinates(reference: object) -> tuple[str, str, str]:
    """Split ``registry.terraform.io/namespace/type`` into its components."""
    if not isinstance(reference, str):
        raise ValueError("terraform_provider.reference must be a string")
    match = PROVIDER_REFERENCE.match(reference.strip())
    if not match:
        raise ValueError(
            f"terraform_provider.reference {reference!r} must be "
            "<hostname>/<namespace>/<type>"
        )
    return match.group("hostname"), match.group("namespace"), match.group("type")


def verify_provider_archive(archive: Path, version: str, platform: str, label: str) -> None:
    """Prove an archive carries the executable layout Terraform requires.

    A correctly signed zip is still uninstallable if it does not contain
    ``terraform-provider-streamline_v<version>`` at its root: Terraform locates
    the plugin purely by that name. Checking the signature without checking the
    payload's shape verifies provenance, not installability.
    """
    goos = platform.split("_", 1)[0]
    expected = f"{TERRAFORM_PROVIDER_NAME}_v{version}"
    if goos == "windows":
        expected += ".exe"

    try:
        with zipfile.ZipFile(archive) as bundle:
            infos = bundle.infolist()
    except zipfile.BadZipFile as error:
        raise ValueError(f"{label}: not a readable zip archive: {error}") from None

    names = [info.filename for info in infos]

    # Reject path traversal before anything extracts this archive. A tester
    # following the published instructions would unpack it on their machine.
    for name in names:
        pure = Path(name)
        if pure.is_absolute() or ".." in pure.parts or name.startswith("/"):
            raise ValueError(f"{label}: unsafe archive member path {name!r}")

    executables = [
        name for name in names if Path(name).name.startswith(f"{TERRAFORM_PROVIDER_NAME}_v")
    ]
    if expected not in names:
        raise ValueError(
            f"{label}: archive does not contain {expected!r} "
            f"(members: {sorted(names)})"
        )
    # More than one candidate executable makes the plugin Terraform selects
    # ambiguous, including the possibility of shadowing with another version.
    if executables != [expected]:
        raise ValueError(
            f"{label}: expected exactly one provider executable {expected!r}, "
            f"found {sorted(executables)}"
        )

    entry = next(info for info in infos if info.filename == expected)
    if entry.is_dir():
        raise ValueError(f"{label}: {expected} is a directory, not an executable")
    if entry.file_size == 0:
        raise ValueError(f"{label}: {expected} is empty")
    mode = entry.external_attr >> 16
    if goos != "windows" and mode and not mode & 0o111:
        raise ValueError(
            f"{label}: {expected} is not marked executable (mode {mode:o})"
        )


def terraform_init_offline(
    mirror: Path,
    coordinates: tuple[str, str, str],
    version: str,
    directory: Path,
) -> None:
    """Run an offline ``terraform init`` against the local mirror.

    Terraform is a required part of the Terraform-track proof. A missing
    executable or failed init is fatal rather than reducing verification to
    archive inspection.
    """
    if shutil.which("terraform") is None:
        raise ValueError(
            "terraform executable is required for an enabled terraform track; "
            "offline terraform init is mandatory"
        )

    hostname, namespace, provider_type = coordinates
    workspace = directory / "terraform-init"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "main.tf").write_text(
        "terraform {\n"
        "  required_providers {\n"
        f"    {provider_type} = {{\n"
        f'      source  = "{hostname}/{namespace}/{provider_type}"\n'
        f'      version = "{version}"\n'
        "    }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )

    cli_config = directory / "terraform.tfrc"
    # `direct` is excluded for every provider so a missing or unusable mirror
    # entry fails here instead of silently reaching the network and "passing"
    # on a package this verification never inspected.
    cli_config.write_text(
        "provider_installation {\n"
        "  filesystem_mirror {\n"
        f'    path    = "{mirror}"\n'
        f'    include = ["{hostname}/{namespace}/{provider_type}"]\n'
        "  }\n"
        "  direct {\n"
        '    exclude = ["*/*/*"]\n'
        "  }\n"
        "}\n",
        encoding="utf-8",
    )

    environment = dict(os.environ)
    environment.update(
        {
            "TF_CLI_CONFIG_FILE": str(cli_config),
            "TF_IN_AUTOMATION": "1",
            "TF_INPUT": "0",
            "CHECKPOINT_DISABLE": "1",
            "TF_PLUGIN_CACHE_DIR": str(directory / "plugin-cache"),
        }
    )
    (directory / "plugin-cache").mkdir(exist_ok=True)

    result = subprocess.run(
        ["terraform", "init", "-backend=false", "-input=false", "-no-color"],
        cwd=workspace,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(
            "terraform init could not install the declared provider version "
            f"{version} from the verified local mirror:\n"
            f"{result.stdout}\n{result.stderr}"
        )


def verify_terraform_packages(
    provider: dict[str, object], checksums_path: Path, directory: Path
) -> None:
    """Prove the declared provider package set is real, intact, and installable.

    The signed checksum manifest establishes *what the release contains*. This
    function reconciles the manifest's declared package list against it and
    then verifies each archive end to end, so that:

    * a package declared but absent from the signed checksums (unknown),
    * a package present in the signed checksums but not declared (missing),
    * and any archive whose embedded version is not the declared one
      (opposite-version)

    all fail closed rather than being reported as a verified release.
    """
    version = provider.get("version")
    if not isinstance(version, str) or not version:
        raise ValueError("terraform_provider.version is required")
    coordinates = provider_coordinates(provider.get("reference"))

    packages = provider.get("packages")
    if not isinstance(packages, list) or not packages:
        raise ValueError(
            "terraform_provider.packages must list the provider archives for an "
            "enabled terraform track; a signed checksum file alone does not "
            "prove any package is installable"
        )

    signed = parse_checksum_manifest(checksums_path)
    signed_archives = {
        name: digest
        for name, digest in signed.items()
        if PROVIDER_ARCHIVE.match(name)
    }
    if not signed_archives:
        raise ValueError(
            "terraform checksum manifest lists no "
            f"{TERRAFORM_PROVIDER_NAME}_<version>_<os>_<arch>.zip archives"
        )

    # A signed manifest that mixes versions cannot be reconciled with a single
    # declared version; refuse rather than pick one.
    signed_versions = {
        PROVIDER_ARCHIVE.match(name).group("version") for name in signed_archives
    }
    if signed_versions != {version}:
        raise ValueError(
            f"terraform checksum manifest covers version(s) {sorted(signed_versions)} "
            f"but terraform_provider.version is {version!r}"
        )

    declared: dict[str, dict[str, str]] = {}
    for index, package in enumerate(packages):
        label = f"terraform_provider.packages[{index}]"
        if not isinstance(package, dict):
            raise ValueError(f"{label} must be an object")
        url = require_https(package.get("url"), f"{label}.url")
        platform = package.get("platform")
        digest = package.get("sha256")
        if not isinstance(platform, str) or not platform:
            raise ValueError(f"{label}.platform is required")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError(f"{label}.sha256 must be a lowercase SHA-256 digest")

        filename = Path(urlparse(url).path).name
        match = PROVIDER_ARCHIVE.match(filename)
        if not match:
            raise ValueError(
                f"{label}.url must end in "
                f"{TERRAFORM_PROVIDER_NAME}_<version>_<os>_<arch>.zip, got {filename!r}"
            )
        if match.group("version") != version:
            raise ValueError(
                f"{label}: archive {filename!r} declares version "
                f"{match.group('version')!r}, not {version!r}"
            )
        archive_platform = f"{match.group('os')}_{match.group('arch')}"
        if archive_platform != platform:
            raise ValueError(
                f"{label}.platform is {platform!r} but the archive name says "
                f"{archive_platform!r}"
            )
        if filename in declared:
            raise ValueError(f"{label}: duplicate package {filename!r}")
        declared[filename] = {"platform": platform, "url": url, "sha256": digest}

    unknown = sorted(set(declared) - set(signed_archives))
    if unknown:
        raise ValueError(
            f"terraform_provider.packages declares archives absent from the "
            f"signed checksum manifest: {unknown}"
        )
    undeclared = sorted(set(signed_archives) - set(declared))
    if undeclared:
        raise ValueError(
            "the signed checksum manifest contains provider archives that "
            f"terraform_provider.packages does not declare: {undeclared}"
        )

    platforms = {entry["platform"] for entry in declared.values()}
    missing_platforms = REQUIRED_TERRAFORM_PLATFORMS - platforms
    if missing_platforms:
        raise ValueError(
            f"terraform_provider.packages is missing required platforms: "
            f"{sorted(missing_platforms)}"
        )

    hostname, namespace, provider_type = coordinates
    # Terraform's "packed" filesystem mirror layout:
    #   <mirror>/<hostname>/<namespace>/<type>/<archive>.zip
    mirror = directory / "terraform-mirror"
    mirror_dir = mirror / hostname / namespace / provider_type
    mirror_dir.mkdir(parents=True, exist_ok=True)

    for filename in sorted(declared):
        entry = declared[filename]
        label = f"terraform-package[{entry['platform']}]"
        archive = mirror_dir / filename
        download(entry["url"], archive)

        actual = sha256_file(archive)
        expected = signed_archives[filename]
        if actual != expected:
            raise ValueError(
                f"{label}: {filename} hashes to {actual}, but the signed "
                f"checksum manifest declares {expected}"
            )
        if actual != entry["sha256"]:
            raise ValueError(
                f"{label}: {filename} hashes to {actual}, but the release "
                f"candidate manifest declares {entry['sha256']}"
            )
        verify_provider_archive(archive, version, entry["platform"], label)

    print(
        f"Verified {len(declared)} Terraform provider package(s) for {version} "
        f"against the signed checksum manifest."
    )

    terraform_init_offline(mirror, coordinates, version, directory)
    print(
        "terraform init installed the declared provider version from the "
        "verified local filesystem mirror (offline)."
    )


def verify_image(
    item: dict[str, str],
    directory: Path,
    label: str,
    inherited_status: str | None = None,
) -> None:
    """Verify a published container image, failing closed on any weak status.

    ``inherited_status`` is the status of the enclosing artifact for nested
    images (the Kubernetes bundle members), which carry no status of their own.
    An image entry that declares its own status must declare ``published``; a
    missing or null status never passes.
    """
    if not isinstance(item, dict):
        raise ValueError(f"{label}: manifest entry is missing or malformed")
    status = item["status"] if "status" in item else inherited_status
    if status != "published":
        raise ValueError(f"{label}: status must be 'published' for an enabled track")
    for field in ("reference", "digest", "signature_identity", "oidc_issuer"):
        if not item.get(field):
            raise ValueError(f"{label}: {field} is required")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", item["digest"]):
        raise ValueError(f"{label}: digest must be an immutable sha256 digest")
    reference = f"{item['reference']}@{item['digest']}"
    run("docker", "manifest", "inspect", reference)
    run(
        "cosign",
        "verify",
        "--certificate-identity",
        item["signature_identity"],
        "--certificate-oidc-issuer",
        item["oidc_issuer"],
        reference,
    )
    repository = source_repository(item["signature_identity"])
    run(
        "slsa-verifier",
        "verify-image",
        "--source-uri",
        f"github.com/{repository}",
        reference,
    )
    if item.get("provenance_url"):
        download(item["provenance_url"], directory / f"{label}.provenance")


def check_url(url: str) -> None:
    require_https(url, "check_url")
    with urlopen(url, timeout=30) as response:
        if response.status >= 400:
            raise ValueError(f"{url}: HTTP {response.status}")


def artifact_items(
    artifacts: dict[str, object], name: str, required_platforms: set[str] | None = None
) -> list[dict[str, str]]:
    """Return a non-empty item list for an enabled artifact, or fail closed."""
    artifact = artifacts.get(name)
    if not isinstance(artifact, dict):
        raise ValueError(f"{name}: manifest entry is missing or malformed")
    if artifact.get("status") != "published":
        raise ValueError(f"{name}: status must be 'published' for an enabled track")
    items = artifact.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError(f"{name}: no artifacts listed for an enabled track")
    if required_platforms is not None:
        platforms = {
            item.get("platform") for item in items if isinstance(item, dict)
        }
        missing = required_platforms - platforms
        if missing:
            raise ValueError(f"{name}: missing platforms {sorted(missing)}")
    return items


def require_published(
    artifacts: dict[str, object], name: str, *fields: str
) -> dict[str, object]:
    """Return a published artifact entry, or fail closed.

    Used for the artifact shapes that carry fields directly instead of an
    ``items`` list. Without this gate an ``unpublished`` entry whose fields
    happen to be filled in would be reported as verified.
    """
    artifact = artifacts.get(name)
    if not isinstance(artifact, dict):
        raise ValueError(f"{name}: manifest entry is missing or malformed")
    if artifact.get("status") != "published":
        raise ValueError(f"{name}: status must be 'published' for an enabled track")
    for field in fields:
        if not artifact.get(field):
            raise ValueError(f"{name}: {field} is required")
    return artifact


def tracks_to_verify(
    manifest: dict[str, object], required_tracks: set[str]
) -> set[str]:
    """Select tracks, refusing to turn an explicit release gate into a skip."""
    status = manifest.get("program_status")
    if status not in {"blocked", "ready", "closed"}:
        raise ValueError(f"unknown program_status {status!r}")

    declared = manifest.get("supported_tracks")
    if not isinstance(declared, list) or not all(
        isinstance(track, str) for track in declared
    ):
        raise ValueError("supported_tracks must be a list of strings")
    declared_tracks = set(declared)
    unknown = declared_tracks - SUPPORTED_TRACKS
    if unknown:
        raise ValueError(f"supported_tracks contains unknown tracks: {sorted(unknown)}")

    if required_tracks:
        if status != "ready":
            raise ValueError(
                f"required tracks cannot be verified while program_status is {status!r}"
            )
        missing = required_tracks - declared_tracks
        if missing:
            raise ValueError(
                f"release manifest does not enable required tracks: {sorted(missing)}"
            )
        return required_tracks

    if status != "ready":
        return set()
    return declared_tracks


def required_tools(tracks: set[str]) -> set[str]:
    """Return the external verifiers needed by the selected tracks."""
    tools = {"cosign", "slsa-verifier"}
    if tracks & {"sdk", "containers", "kubernetes", "upgrade", "cloud"}:
        tools.add("docker")
    if "terraform" in tracks:
        tools.add("terraform")
    return tools


def verify_tracks(
    manifest: dict[str, object],
    tracks: set[str],
    *,
    verify_program_evidence: bool,
) -> None:
    """Verify the artifacts needed by ``tracks``."""
    release_candidate = manifest.get("release_candidate")
    if not isinstance(release_candidate, str) or not release_candidate:
        raise ValueError("release_candidate is required for artifact verification")
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("artifacts must be an object")

    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)

        if tracks & {"sdk", "containers", "kubernetes", "upgrade", "cloud"}:
            verify_image(artifacts["core_image"], directory, "core-image")

        if tracks & {"core-cli", "upgrade", "documentation"}:
            for index, item in enumerate(
                artifact_items(artifacts, "core_archives", REQUIRED_CORE_ARCHIVES)
            ):
                verify_blob(item, release_candidate, directory, f"core-{index}")

        if "desktop" in tracks:
            for index, item in enumerate(
                artifact_items(
                    artifacts, "desktop_installers", REQUIRED_DESKTOP_INSTALLERS
                )
            ):
                verify_blob(item, release_candidate, directory, f"desktop-{index}")

        if "sdk" in tracks:
            supported_sdks = set(manifest.get("supported_sdks") or ())
            if not supported_sdks:
                raise ValueError("the sdk track requires supported_sdks")
            items = artifact_items(artifacts, "sdk_packages")
            packaged = {item.get("sdk") for item in items if isinstance(item, dict)}
            if packaged != supported_sdks:
                raise ValueError(
                    f"sdk_packages {sorted(packaged)} do not match supported_sdks "
                    f"{sorted(supported_sdks)}"
                )
            for index, item in enumerate(items):
                verify_blob(item, release_candidate, directory, f"sdk-{index}")

        if "kubernetes" in tracks:
            bundle = artifacts["kubernetes_bundle"]
            if not isinstance(bundle, dict):
                raise ValueError("kubernetes_bundle: manifest entry is malformed")
            bundle_status = bundle.get("status")
            if bundle_status != "published":
                raise ValueError(
                    "kubernetes_bundle: status must be 'published' for an enabled track"
                )
            verify_image(bundle["helm_chart"], directory, "helm-chart", bundle_status)
            verify_image(
                bundle["operator_image"], directory, "operator-image", bundle_status
            )

        if "terraform" in tracks:
            provider = require_published(
                artifacts,
                "terraform_provider",
                "version",
                "reference",
                "checksum_manifest_url",
                "checksum_manifest_sha256",
                "signature_url",
                "certificate_url",
                "provenance_url",
                "signature_identity",
                "oidc_issuer",
                "packages",
            )
            checksums = verify_blob(
                {
                    "url": provider["checksum_manifest_url"],
                    "sha256": provider["checksum_manifest_sha256"],
                    "signature_url": provider["signature_url"],
                    "certificate_url": provider["certificate_url"],
                    "provenance_url": provider["provenance_url"],
                    "signature_identity": provider["signature_identity"],
                    "oidc_issuer": provider["oidc_issuer"],
                },
                release_candidate,
                directory,
                "terraform-checksums",
            )
            # A verified checksum manifest only says "these digests are
            # authentic". It says nothing about whether the declared packages
            # exist, match those digests, or contain an installable provider —
            # which is what a tester actually needs.
            verify_terraform_packages(provider, checksums, directory)

        if verify_program_evidence:
            check_url(manifest["smoke_checks"]["evidence_url"])
            check_url(manifest["known_issues_url"])
        # Mirrors TRACK_ARTIFACTS in validate-tester-program.py: both the cloud
        # and terraform tracks depend on a published cloud environment.
        if tracks & {"cloud", "terraform"}:
            cloud_environment = require_published(
                artifacts,
                "cloud_environment",
                "environment_reference",
                "instructions_url",
            )
            check_url(cloud_environment["instructions_url"])
        if "documentation" in tracks:
            documentation = require_published(
                artifacts, "documentation", "url", "source_url"
            )
            check_url(documentation["url"])
            check_url(documentation["source_url"])
        if "upgrade" in tracks:
            upgrade = require_published(artifacts, "upgrade", "instructions_url")
            check_url(upgrade["instructions_url"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        type=Path,
        default=MANIFEST,
        help="Release-candidate manifest to verify",
    )
    parser.add_argument(
        "--require-track",
        action="append",
        choices=sorted(SUPPORTED_TRACKS),
        default=[],
        help="Fail rather than skip unless this enabled track verifies",
    )
    parser.add_argument(
        "--require-installers",
        action="store_true",
        help=(
            "Require an active public installer plus verified core CLI and "
            "desktop installer assets"
        ),
    )
    parser.add_argument(
        "--installer-script",
        type=Path,
        default=DEFAULT_INSTALLER,
        help="Installer checked by --require-installers",
    )
    args = parser.parse_args(argv)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("release candidate manifest must be a JSON object")

    required_tracks = set(args.require_track)
    if args.require_installers:
        verify_installer_script(args.installer_script)
        required_tracks.update(INSTALLER_TRACKS)

    tracks = tracks_to_verify(manifest, required_tracks)
    if not tracks:
        print(
            f"Artifact verification skipped for status "
            f"{manifest.get('program_status')!r}."
        )
        return 0

    for tool in sorted(required_tools(tracks)):
        if shutil.which(tool) is None:
            raise RuntimeError(f"required verification tool is missing: {tool}")

    verify_tracks(
        manifest,
        tracks,
        verify_program_evidence=not required_tracks,
    )
    if required_tracks:
        print(
            f"All required tester tracks are publicly available and verified: "
            f"{', '.join(sorted(tracks))}."
        )
    else:
        print("All enabled tester artifacts are publicly available and verified.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as error:
        print(f"Tester artifact verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
