# Streamline Tester Program

This directory is the single source of truth for recruiting and coordinating
release-candidate testers across Streamline repositories.

## Current Status

**Interest collection is open. Test execution is blocked.**

You may start gathering names, platforms, languages, and areas of interest.
Do not send installation instructions or ask testers to execute scenarios until
[`release-candidate.json`](release-candidate.json) has `program_status: "ready"`.

The current blockers are recorded in that manifest so testers never have to
infer readiness from chat messages, branches, or draft releases.

## Program Goals

1. Verify that a new user can install and understand Streamline.
2. Verify core produce/consume behavior on supported platforms.
3. Verify SDK, desktop, deployment, and upgrade workflows with real users.
4. Collect reproducible evidence without collecting secrets or private data.
5. Make release decisions from explicit coverage and severity criteria.

This is not a load-testing, penetration-testing, or production certification
program. Those require separately approved environments and security processes.

## Entry Gate

Maintainers may change `program_status` to `ready` only when all items are true:

- A release candidate tag and immutable commit SHA exist.
- Every artifact required by an enabled tester track has an immutable
  reference, checksum/digest, signature, and provenance where applicable.
- Artifacts required by every enabled track are publicly retrievable from a
  clean environment without development overrides.
- Instructions and artifacts for every enabled track reference the same exact
  release candidate.
- The required internal smoke checks are green.
- Smoke checks identify the same RC and commit and finish within 72 hours before
  the test window opens.
- Known issues, unsupported platforms, and data-loss risks are documented.
- A triage owner and backup owner are assigned for the test window.
- Both triage owners have triage-or-higher access to the governance repository.
- A start date, end date, and response-time expectation are published.
- CI has downloaded and cryptographically verified every enabled public
  artifact, signature, certificate, provenance record, and image digest.

## Tester Tracks

| Track | Intended testers | Primary scenarios |
|---|---|---|
| Core CLI | Developers evaluating local streaming | `CORE-001`, `CORE-002` |
| SDK | Application developers for one language | `SDK-001`, `SDK-002` |
| Desktop | Users who prefer a native application | `DESKTOP-001` |
| Containers | Docker operators | `CONTAINER-001` |
| Kubernetes | Kubernetes, Helm, and operator users | `K8S-001` |
| Terraform | Infrastructure-as-code users | `TERRAFORM-001` |
| Upgrade | Existing Streamline users | `UPGRADE-001` |
| Documentation | First-time users following only published docs | `DOCS-001` |
| Cloud specialists | Internal/approved cloud infrastructure testers | `CLOUD-001` |

Scenario details are in [SCENARIOS.md](SCENARIOS.md). Required coverage and
recruitment targets are in [MATRIX.md](MATRIX.md).
Use the approved messages in [RECRUITMENT.md](RECRUITMENT.md) for interest
collection, invitations, daily updates, and closure.

## One Tester Workflow

1. Read the release candidate manifest and confirm it is `ready`.
2. Choose one track and record the assigned scenario IDs.
3. Use a disposable environment with no production data or credentials.
4. Verify the artifact checksum before installation.
5. Execute scenarios exactly as written before trying exploratory variations.
6. Record pass, fail, or blocked for every assigned scenario.
7. If all assigned scenarios pass, file one consolidated completion report.
   If you find defects, file one separate report per distinct behavior and list
   every scenario affected by that behavior.
8. Report suspected security vulnerabilities privately using
   [SECURITY.md](../SECURITY.md), never in a public issue.
9. Remove test artifacts and local data when finished.

## Tester Evidence

Useful evidence:

- Version output and installation method.
- Operating system, architecture, runtime, and SDK version.
- Exact scenario ID and the first failing step.
- Sanitized command output, logs, screenshots, or short recordings.
- Whether the behavior reproduces in a fresh environment.

Never submit:

- API keys, passwords, certificates, tokens, private repository URLs.
- Production topic payloads, customer data, or personally identifiable data.
- Full environment dumps or unrestricted support bundles.

## Communication Rules

- GitHub issues are the canonical record for non-security findings.
- Discussions or chat may coordinate, but decisions and reproductions must be
  linked back to an issue.
- One defect issue describes one behavior; a no-defect completion report may
  summarize all assigned scenarios.
- Maintainers apply severity and release-blocking labels after triage.
- Testers should not be asked to debug source code unless they volunteered for
  the contributor track.

## Maintainer Workflow

1. Collect tester interest using the questionnaire in [MATRIX.md](MATRIX.md).
2. Assign cohorts without committing tester personal information to this repo.
3. Publish a ready release manifest and freeze scenario wording for the window.
4. Run `scripts/verify-tester-artifacts.py` in the release CI environment.
5. Run `scripts/sync-tester-report-form.py` so the execution report appears in
   the issue chooser only for a ready window.
6. Triage reports using [TRIAGE.md](TRIAGE.md).
7. Publish a daily known-issues update during active testing.
8. Close the window using the exit criteria in [TRIAGE.md](TRIAGE.md), update
   the manifest, and run the sync script again to hide the execution form.
