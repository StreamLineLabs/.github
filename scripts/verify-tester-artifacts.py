#!/usr/bin/env python3
"""Download and cryptographically verify artifacts for a ready tester window."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "TESTING" / "release-candidate.json"


def run(*command: str) -> None:
    subprocess.run(command, check=True)


def download(url: str, destination: Path) -> None:
    with urlopen(url, timeout=60) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)


def source_repository(identity: str) -> str:
    match = re.match(r"https://github\.com/([^/]+/[^/]+)/\.github/workflows/", identity)
    if not match:
        raise ValueError(f"cannot derive source repository from {identity!r}")
    return match.group(1)


def verify_blob(
    item: dict[str, str],
    release_candidate: str,
    directory: Path,
    label: str,
) -> None:
    artifact = directory / f"{label}-{Path(urlparse(item['url']).path).name}"
    signature = directory / f"{label}.sig"
    certificate = directory / f"{label}.pem"
    provenance = directory / f"{label}.intoto.jsonl"
    download(item["url"], artifact)
    download(item["signature_url"], signature)
    download(item["certificate_url"], certificate)
    download(item["provenance_url"], provenance)

    hasher = hashlib.sha256()
    with artifact.open("rb") as artifact_file:
        for chunk in iter(lambda: artifact_file.read(1024 * 1024), b""):
            hasher.update(chunk)
    digest = hasher.hexdigest()
    if digest != item["sha256"]:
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


def verify_image(item: dict[str, str], directory: Path, label: str) -> None:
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
    with urlopen(url, timeout=30) as response:
        if response.status >= 400:
            raise ValueError(f"{url}: HTTP {response.status}")


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("program_status") != "ready":
        print(f"Artifact verification skipped for status {manifest.get('program_status')!r}.")
        return 0

    for tool in ("cosign", "slsa-verifier", "docker"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"required verification tool is missing: {tool}")

    release_candidate = manifest["release_candidate"]
    tracks = set(manifest["supported_tracks"])
    artifacts = manifest["artifacts"]

    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)

        if tracks & {"sdk", "containers", "kubernetes", "upgrade", "cloud"}:
            verify_image(artifacts["core_image"], directory, "core-image")

        if tracks & {"core-cli", "upgrade", "documentation"}:
            for index, item in enumerate(artifacts["core_archives"]["items"]):
                verify_blob(item, release_candidate, directory, f"core-{index}")

        if "desktop" in tracks:
            for index, item in enumerate(artifacts["desktop_installers"]["items"]):
                verify_blob(item, release_candidate, directory, f"desktop-{index}")

        if "sdk" in tracks:
            for index, item in enumerate(artifacts["sdk_packages"]["items"]):
                verify_blob(item, release_candidate, directory, f"sdk-{index}")

        if "kubernetes" in tracks:
            bundle = artifacts["kubernetes_bundle"]
            verify_image(bundle["helm_chart"], directory, "helm-chart")
            verify_image(bundle["operator_image"], directory, "operator-image")

        if "terraform" in tracks:
            provider = artifacts["terraform_provider"]
            verify_blob(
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

        check_url(manifest["smoke_checks"]["evidence_url"])
        check_url(manifest["known_issues_url"])
        if "documentation" in tracks:
            check_url(artifacts["documentation"]["url"])
            check_url(artifacts["documentation"]["source_url"])
        if "upgrade" in tracks:
            check_url(artifacts["upgrade"]["instructions_url"])

    print("All enabled tester artifacts are publicly available and verified.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Tester artifact verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
