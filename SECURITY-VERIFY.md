# Verifying Streamline Releases

All Streamline release artifacts — container images, WASM transforms, and CLI
binaries — are signed using [Sigstore cosign](https://docs.sigstore.dev/) in
keyless mode (no private key — identity is bound to the GitHub Actions OIDC
token of the workflow that produced them) and ship with SLSA Level 3 build
provenance.

## Container images

```bash
# Verify the image was built by our docker-publish workflow
cosign verify \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline-deploy/\.github/workflows/docker-publish\.yml@.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  ghcr.io/streamlinelabs/streamline:latest

# Verify the SBOM attestation
cosign verify-attestation \
  --type spdxjson \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline-deploy/.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  ghcr.io/streamlinelabs/streamline:latest

# Verify SLSA provenance with slsa-verifier
slsa-verifier verify-image \
  --source-uri github.com/StreamlineLabs/streamline-deploy \
  ghcr.io/streamlinelabs/streamline@sha256:<digest>
```

## Core Streamline binaries

Each platform tarball/zip ships with a matching `.sig` and `.pem` plus an
overall `checksums.txt(.sig|.pem)`:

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
  --certificate streamline-v0.2.0-x86_64-unknown-linux-gnu.tar.gz.pem \
  --signature  streamline-v0.2.0-x86_64-unknown-linux-gnu.tar.gz.sig \
  --certificate-identity-regexp 'https://github\.com/StreamlineLabs/streamline/\.github/workflows/release\.yml@.*' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  streamline-v0.2.0-x86_64-unknown-linux-gnu.tar.gz

# 4. SLSA L3 provenance (slsa-verifier ≥ v2.4.0)
slsa-verifier verify-artifact \
  --provenance-path streamline-v0.2.0-x86_64-unknown-linux-gnu.tar.gz.intoto.jsonl \
  --source-uri github.com/StreamlineLabs/streamline \
  --source-tag v0.2.0 \
  streamline-v0.2.0-x86_64-unknown-linux-gnu.tar.gz
```

## Marketplace WASM transforms & CLI

Each artifact in a marketplace release is shipped alongside `<artifact>.sig`
and `<artifact>.pem`. To verify:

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

You can also use the GitHub CLI to verify build provenance attestations:

```bash
gh attestation verify <artifact> --owner StreamlineLabs
```

## What's covered

| Repo                          | Artifact            | Cosign | SLSA L3 | SBOM |
| ----------------------------- | ------------------- | :----: | :-----: | :--: |
| streamline-deploy             | container images    | ✅     | ✅      | ✅   |
| streamline-marketplace        | WASM + CLI binaries | ✅     | ✅      | ⏳   |
| streamline (core release)     | binaries            | ✅     | ✅      | ✅   |
| streamline-{go,node,py,…} SDKs | language packages   | n/a (registry-signed) | ⏳ | ⏳ |

✅ = enforced today, ⏳ = planned.
