# Verifying Streamline Releases

Streamline release workflows are configured to sign artifacts with
[Sigstore cosign](https://docs.sigstore.dev/) in keyless mode (no private key —
identity is bound to the GitHub Actions OIDC token of the workflow that produced
them) and to publish build provenance.

**Read this before you rely on the commands below.**

- Signing and provenance are *not* verified end-to-end by organization CI today.
  Coverage differs per repository and per artifact; see
  [What's covered](#whats-covered).
- The provenance level actually achieved depends on organization settings that
  workflow YAML cannot enforce. Those prerequisites are listed in
  [`SUPPLY-CHAIN-PREREQS.md`](./SUPPLY-CHAIN-PREREQS.md) and must be confirmed by
  an administrator before any provenance level is claimed publicly.
- **Verify fail-closed.** If a `.sig`, `.pem`, provenance file, or attestation is
  missing for an artifact, treat that artifact as unverified. A missing file is
  not a pass.
- Replace `${VERSION}` below with the exact release you downloaded (for example
  the value published in the release tag). The examples intentionally do not
  hardcode a version so they cannot drift out of date.

## Container images

Always verify an **immutable digest**, never a floating tag such as `:latest`
or `:0.4.0` — a tag can be repointed after you verify it:

```bash
# Resolve the tag to a digest once, then verify only the digest
DIGEST=$(crane digest ghcr.io/streamlinelabs/streamline:${VERSION})
IMAGE="ghcr.io/streamlinelabs/streamline@${DIGEST}"

# Verify the image was built by our docker-publish workflow
cosign verify \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline-deploy/\.github/workflows/docker-publish\.yml@.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  "${IMAGE}"

# Verify the SBOM attestation, if the release publishes one
cosign verify-attestation \
  --type spdxjson \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline-deploy/.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  "${IMAGE}"

# Verify SLSA provenance with slsa-verifier
slsa-verifier verify-image \
  --source-uri github.com/StreamlineLabs/streamline-deploy \
  "${IMAGE}"
```

## Core Streamline binaries

Where the core release workflow publishes them, each platform tarball/zip has a
matching `.sig` and `.pem` plus an overall `checksums.txt(.sig|.pem)`. Confirm
the files exist in the release assets before trusting a binary:

```bash
# 1. Verify the integrity manifest signature
cosign verify-blob \
  --certificate checksums.txt.pem \
  --signature checksums.txt.sig \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline/\.github/workflows/release\.yml@.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  checksums.txt

# 2. Use it to verify each binary
sha256sum -c checksums.txt

# 3. (Optional) Also verify the per-binary signature directly
cosign verify-blob \
  --certificate streamline-v${VERSION}-x86_64-unknown-linux-gnu.tar.gz.pem \
  --signature  streamline-v${VERSION}-x86_64-unknown-linux-gnu.tar.gz.sig \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline/\.github/workflows/release\.yml@.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  streamline-v${VERSION}-x86_64-unknown-linux-gnu.tar.gz

# 4. Build provenance, when the release publishes an .intoto.jsonl file
#    (slsa-verifier ≥ v2.4.0)
slsa-verifier verify-artifact \
  --provenance-path streamline-v${VERSION}-x86_64-unknown-linux-gnu.tar.gz.intoto.jsonl \
  --source-uri github.com/StreamlineLabs/streamline \
  --source-tag "v${VERSION}" \
  streamline-v${VERSION}-x86_64-unknown-linux-gnu.tar.gz
```

## Marketplace WASM transforms & CLI

Marketplace artifacts are published alongside `<artifact>.sig` and
`<artifact>.pem` when the marketplace release workflow signs them. To verify:

```bash
cosign verify-blob \
  --certificate streamline-marketplace-cli.pem \
  --signature streamline-marketplace-cli.sig \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline-marketplace/\.github/workflows/release\.yml@.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  streamline-marketplace-cli
```

A `SHA256SUMS` file is also published; verify it after downloading:

```bash
sha256sum -c SHA256SUMS
```

## GitHub-native attestations

Where a workflow publishes GitHub-native attestations, the GitHub CLI can verify
them. A `no attestations found` response means the artifact is unverified, not
that it is trusted:

```bash
gh attestation verify <artifact> --owner StreamlineLabs
```

## What's covered

This table records what each release workflow is **configured** to produce. It is
not evidence that a given published release actually carries those materials, and
no organization-wide check currently proves it.

| Repo                          | Artifact            | Cosign signing | Build provenance | SBOM |
| ----------------------------- | ------------------- | :------------: | :--------------: | :--: |
| streamline-deploy             | container images    | configured | configured | configured |
| streamline-marketplace        | WASM + CLI binaries | configured | configured | planned |
| streamline (core release)     | binaries            | configured | configured | configured |
| streamline-{go,node,py,…} SDKs | language packages   | registry-signed only | planned | planned |

- **configured** = the release workflow contains the signing/attestation step.
  Confirm it on the artifact you downloaded using the commands above.
- **planned** = not implemented; do not expect the material to exist.
- **registry-signed only** = integrity comes from the package registry, not from
  a Streamline cosign identity.

### Current release-candidate status

No `v0.4.0-rc.1` release-candidate artifacts are published yet. The authoritative,
machine-readable state — including the blockers — is
[`TESTING/release-candidate.json`](./TESTING/release-candidate.json); the tester
program stays `blocked` until every enabled track's artifacts have been
downloaded and cryptographically verified by CI
(`scripts/verify-tester-artifacts.py`).

The public publish/launch gates invoke that verifier with
`--require-installers`. This mode does not accept the normal `blocked` skip: it
statically rejects a missing, inert, or deliberately disabled
`streamline-deploy/scripts/install.sh`, requires both the `core-cli` and
`desktop` tracks, and downloads and verifies every required installer asset.
The launch remains blocked until all of those checks succeed.

### Terraform provider packages

A signed `SHA256SUMS` manifest proves the listed digests are authentic. It does
not prove that any package exists, that a package matches those digests, or
that the archive contains an installable plugin. For the `terraform` track the
verifier therefore goes further, after verifying the manifest's signature and
provenance:

1. `TESTING/release-candidate.json` must declare every provider package under
   `artifacts.terraform_provider.packages` (`platform`, HTTPS `url`, `sha256`),
   covering `darwin_amd64`, `darwin_arm64`, `linux_amd64`, `linux_arm64`, and
   `windows_amd64`.
2. The declared set is reconciled against the *verified* checksum manifest.
   A declared package that is not in the signed manifest, a signed package that
   is not declared, and any archive whose embedded version is not the declared
   release candidate all fail closed.
3. Every archive is downloaded and hashed against both the signed checksum and
   the declared `sha256`.
4. Each archive must contain exactly one
   `terraform-provider-streamline_v<version>` executable
   (`.exe` on Windows), non-empty, with the executable bit set on non-Windows
   platforms, and no path-traversal members.
5. The archives are laid out as a Terraform *packed* filesystem mirror
   (`<hostname>/<namespace>/<type>/<archive>.zip`). Organization-contract CI
   installs and version-checks Terraform 1.7.5, exercises an offline generated
   mirror fixture on every run, and runs the same
   `terraform init -backend=false` against the verified release mirror whenever
   the Terraform track is enabled. `direct` installation is excluded, proving
   the declared version is actually installable with no network fallback.

When the `terraform` track is enabled, a missing Terraform executable or failed
offline init fails the verification job. There is no archive-only success mode.
