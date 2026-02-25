# Governance

This document describes the governance model for the StreamLine Labs organization and the Streamline project.

## Project Structure

StreamLine Labs is organized as a multi-repository GitHub organization. The core streaming server and its ecosystem of SDKs, operators, and tooling are maintained as separate repositories under unified governance.

## Roles

### Maintainers

Maintainers have full commit access across all organization repositories. They are responsible for:

- Reviewing and merging pull requests
- Triaging issues and setting priorities
- Making release decisions
- Upholding code quality standards and architectural consistency
- Mentoring contributors

Current maintainers are listed in each repository's `CODEOWNERS` file.

### Committers

Committers have write access to specific repositories based on their area of expertise. They can:

- Review and approve pull requests in their area
- Triage issues in their repositories
- Propose and champion RFCs

Committers are nominated by maintainers after sustained, high-quality contributions.

### Contributors

Anyone who contributes code, documentation, bug reports, or participates in discussions. Contributors are recognized in [CONTRIBUTORS.md](CONTRIBUTORS.md).

## Decision Making

### Day-to-Day Decisions

Routine decisions (bug fixes, minor features, documentation) are made by the contributor and reviewer through the standard pull request process. Any maintainer or committer can approve.

### Significant Changes

Changes that affect architecture, public APIs, cross-repo compatibility, or project direction require:

1. An **RFC** following the [RFC Process](RFC_PROCESS.md)
2. Approval from at least **two maintainers**
3. A minimum review period of **5 business days** for community feedback

### Breaking Changes

Breaking changes to stable APIs require:

1. An RFC with a migration path
2. Approval from **all active maintainers**
3. A deprecation period as defined in the [Release Policy](RELEASE_POLICY.md)

## Release Authority

Releases are coordinated by maintainers following the [Release Policy](RELEASE_POLICY.md). Any maintainer can initiate a release. Patch releases for security fixes may be fast-tracked with a single maintainer approval.

## Adding New Repositories

New repositories under the StreamLine Labs organization require:

1. A brief proposal explaining the purpose and scope
2. Approval from at least two maintainers
3. Compliance with organization standards (CI/CD, licensing, code of conduct)

## Code of Conduct

All participants are expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Enforcement is handled by maintainers, with escalation to security@streamlinelabs.dev for serious issues.

## Amendments

Changes to this governance document require an RFC and approval from all active maintainers.
