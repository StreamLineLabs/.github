# Required Org-Level Settings for Supply-Chain Hardening

The cosign keyless signing and SLSA L3 provenance workflows added in
`docker-publish.yml`, `streamline-marketplace/release.yml`, and
`streamline/release.yml` rely on a few GitHub org-level settings that the
workflow YAML alone cannot enforce. Verify each before merging the related PRs.

## 1. OIDC token issuance (id-token: write)

**Why**: Cosign keyless signing and `actions/attest-build-provenance` request
a Sigstore-trusted OIDC token from `token.actions.githubusercontent.com`.
Repos must be allowed to mint these tokens.

**Check** (admin only):

```bash
gh api orgs/StreamlineLabs/actions/permissions \
  --jq '{enabled_repositories, allowed_actions}'
```

**Required state**:
- `enabled_repositories`: `all` (or each affected repo individually enabled)
- Per-repo: Settings → Actions → General → Workflow permissions →
  "Read and write" + "Allow GitHub Actions to create and approve pull requests"

If you previously restricted the OIDC audience, ensure
`https://github.com/StreamlineLabs/*` is allowed in the Sigstore Fulcio policy.

## 2. Allowed actions list

**Why**: The new workflows depend on third-party actions that may be blocked
if the org enforces an allow-list.

**Check**:

```bash
gh api orgs/StreamlineLabs/actions/permissions/selected-actions
```

**Must allow** (or have `github_owned_allowed: true` AND `verified_allowed: true`):

| Action | Used in |
|---|---|
| `sigstore/cosign-installer@v3` | all release workflows |
| `EmbarkStudios/cargo-deny-action@v2` | rust-ci, streamline ci |
| `rustsec/audit-check@v2.0.0` | rust-ci, streamline ci |
| `actions/attest-build-provenance@v1` / `@v2` | release workflows |
| `actions/attest-sbom@v2` | streamline release |
| `anchore/sbom-action@v0` | docker-publish |
| `slsa-framework/slsa-github-generator/.github/workflows/*@v2.0.0` | reusable SLSA workflows |
| `peter-evans/create-pull-request@v6` | weekly-changelog |
| `aquasecurity/trivy-action@master` | docker-publish |

If the allow-list is restrictive, add these patterns:

```bash
gh api -X PUT orgs/StreamlineLabs/actions/permissions/selected-actions \
  -f github_owned_allowed=true \
  -f verified_allowed=true \
  -f 'patterns_allowed[]=sigstore/*' \
  -f 'patterns_allowed[]=slsa-framework/slsa-github-generator/*' \
  -f 'patterns_allowed[]=EmbarkStudios/cargo-deny-action@*' \
  -f 'patterns_allowed[]=rustsec/audit-check@*' \
  -f 'patterns_allowed[]=anchore/sbom-action@*' \
  -f 'patterns_allowed[]=peter-evans/create-pull-request@*' \
  -f 'patterns_allowed[]=aquasecurity/trivy-action@*'
```

## 3. Reusable workflow access

**Why**: The SLSA generator is a *reusable* workflow defined in another org
(`slsa-framework`). Some org policies block calling reusable workflows from
outside the org.

**Check**: Settings → Actions → General → "Access" panel must include
"Accessible from repositories outside this organization" or explicitly allow
`slsa-framework/slsa-github-generator`.

## 4. Branch protection on main

**Why**: To get the SLSA L3 "non-falsifiability" guarantee, only protected
branches/tags should be allowed to publish releases.

**Required**:
- `main` requires PR + status checks (cargo-audit, cargo-deny, version-lockstep,
  sdk-parity).
- Tags matching `v*` should only be pushable by maintainers (configurable via
  rulesets: Settings → Rules → Rulesets).

## 5. Secrets needed

| Secret | Used by | Required |
|---|---|---|
| `GITHUB_TOKEN` | all (auto-injected) | yes |
| `DOCKERHUB_USERNAME` / `DOCKERHUB_TOKEN` | `streamline-deploy/docker-publish.yml` | only if mirroring to Docker Hub |
| `CARGO_REGISTRY_TOKEN` | `streamline/release.yml` | yes (publish to crates.io) |
| `HOMEBREW_TAP_TOKEN` | `streamline/release.yml` | yes (homebrew dispatch) |

Cosign **does not** need a `COSIGN_KEY` secret in keyless mode — that's the
whole point. If you ever see a workflow asking for one, switch it to keyless.

## Verification snippets for users

After a release, anyone can independently verify it; see
[`SECURITY-VERIFY.md`](./SECURITY-VERIFY.md).
