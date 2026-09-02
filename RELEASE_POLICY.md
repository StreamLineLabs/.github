# Release Policy

## Versioning

Streamline follows [Semantic Versioning](https://semver.org/):
- **Major** (X.0.0): Breaking API changes, protocol incompatibilities
- **Minor** (0.X.0): New features, non-breaking changes
- **Patch** (0.0.X): Bug fixes, security patches

## Release Cadence

- **Minor releases**: Every 6-8 weeks during active development (pre-1.0)
- **Patch releases**: As needed for critical bugs or security issues
- **Pre-releases**: Alpha/beta/RC tags for early testing

## Stability Tiers

| Tier | Description | Breaking Changes |
|------|-------------|------------------|
| **Stable** | Production-ready | Major versions only |
| **Beta** | Feature-complete, API may evolve | Minor versions with notice |
| **Experimental** | Under development | Any release without notice |

See [ROADMAP.md](./ROADMAP.md) for current module stability tiers.

## Deprecation Policy

1. Features are deprecated with `#[deprecated]` annotations
2. Deprecated features remain functional for 2 minor releases
3. Removal is announced in CHANGELOG.md
4. See `docs/DEPRECATIONS.md` for current deprecations

## Support Policy

- **Current release**: Full support (bug fixes + security patches)
- **Previous minor**: Security patches only
- **Older releases**: Community support via GitHub Discussions

## Release-Candidate Testing

Pre-releases intended for external testing follow the
[Tester Program](TESTING/README.md). Maintainers must not open an execution
window until its release manifest is `ready`, immutable artifacts and checksums
are published, and triage ownership is assigned. Release decisions use the
severity and exit criteria in [TESTING/TRIAGE.md](TESTING/TRIAGE.md).

## SDK Versioning

SDKs follow the same semantic versioning and are released in lockstep with the
server: `scripts/check-version-lockstep.sh` requires every repository to declare
the same version as `streamline/Cargo.toml` at release time.

- While the project is pre-1.0, an SDK `0.Y.z` is compatible with server `0.Y.z`;
  the minor component carries the compatibility contract.
- After 1.0, SDK `X.y.z` is compatible with server `X.*`.
- Patch releases within the same minor stay wire-compatible, so a patch upgrade
  on one side does not force an upgrade on the other.

This section deliberately states the rule instead of naming a specific release,
so it cannot silently describe an obsolete version. The versions actually
supported at any moment are the ones published in each repository's
`CHANGELOG.md`.

## Release Artifact Integrity

Signing, provenance, and SBOM coverage is per artifact and is **not** uniformly
enforced by organization CI. Do not describe a release as signed or attested
without checking it. [`SECURITY-VERIFY.md`](./SECURITY-VERIFY.md) records the
current per-repository status and the verification commands;
[`SUPPLY-CHAIN-PREREQS.md`](./SUPPLY-CHAIN-PREREQS.md) records the organization
settings those guarantees depend on.

*Last updated: 2026-09-02*
