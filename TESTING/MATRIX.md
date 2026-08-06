# Tester Coverage Matrix

Recruit for coverage, not raw headcount. Store assignments in a private project
or issue tracker; do not commit names, emails, or private environment details.

## Recommended Cohorts

| Cohort | Target size | Required background |
|---|---:|---|
| Internal alpha | 5-8 | Maintainers and contributors who can diagnose failures |
| Closed developer beta | 15-25 | New users and application developers |
| Operations beta | 6-10 | Docker, Kubernetes, observability, and upgrade experience |
| Desktop beta | 6-10 | Non-Rust users across supported desktop platforms |
| SDK specialists | 2 per supported SDK | Idiomatic experience in the selected language |

Do not expand a cohort while an `S0` issue is open.

## Minimum Environment Coverage

| Environment | Minimum testers | Scenarios |
|---|---:|---|
| macOS Apple Silicon | 2 | `CORE-001`, `CORE-002`, `DESKTOP-001` |
| macOS Intel | 1 | `CORE-001`, `DESKTOP-001` |
| Ubuntu x86_64 | 2 | `CORE-001`, `CORE-002`, `CONTAINER-001` |
| Linux ARM64 | 1 | `CORE-001`, `CONTAINER-001` |
| Windows x86_64 | 2 | `DESKTOP-001`, one SDK track |
| Docker Desktop | 2 | `CONTAINER-001` |
| Kubernetes 1.27+ | 2 clusters | `K8S-001` |
| Terraform 1.7+ | 2 | `TERRAFORM-001` |
| Previous supported release | 2 | `UPGRADE-001` |
| First-time docs users | 5 | `DOCS-001` |

## SDK Coverage

Assign at least one `SDK-001` and `SDK-002` run for every SDK declared supported
by the release manifest. Assign two independent testers for SDKs used in
release-blocking integrations.

| SDK | Runtime details to capture |
|---|---|
| Java | JDK and Maven/Gradle version |
| Python | Python version and installer/environment tool |
| Go | Go version and CGO enabled/disabled |
| Node.js | Node version and package manager |
| Rust | Rust toolchain and enabled features |
| .NET | SDK/runtime version |
| Kotlin | JDK and Gradle version |
| Swift | Xcode/Swift version and host OS |
| Browser/WASM | Browser name/version and transport |

The Terraform track additionally records Terraform version, provider version,
and whether installation came from the public registry.

## Interest Questionnaire

Collect only what is needed for assignment:

1. GitHub handle or preferred contact channel.
2. Operating systems and CPU architectures available.
3. Languages/SDKs used regularly.
4. Docker or Kubernetes experience.
5. Existing Streamline experience: none, evaluation, development, production.
6. Time available during the published test window.
7. Accessibility needs or constraints.
8. Whether the tester accepts sanitized logs/screenshots in public issues.

## Assignment Record Template

Keep this in a private project, not in the repository:

| Tester ID | Cohort | Track | Platform | Scenario IDs | Status | Report links |
|---|---|---|---|---|---|---|
| T-001 | Closed beta | Core CLI | Ubuntu x86_64 | CORE-001, CORE-002 | Invited | — |

Allowed statuses: `Interested`, `Invited`, `In progress`, `Completed`,
`Blocked`, `Withdrawn`.
