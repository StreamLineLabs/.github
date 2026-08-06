# Release Candidate Scenarios

Use only the artifact version and URLs from
[`release-candidate.json`](release-candidate.json). Replace values shown as
`<...>` with manifest values; do not substitute `latest`.

## CORE-001 - Install and Start

**Purpose:** Verify a first-time local installation and management API.

**Prerequisites:** Disposable macOS or Linux environment; ports 9092 and 9094
available.

1. Download the correct archive and verify its SHA-256 digest.
2. Install `streamline` and `streamline-cli` on `PATH`.
3. Run `streamline --version` and `streamline-cli --version`.
4. Start the server with a new temporary data directory.
5. Request `/health`, `/health/ready`, and `/info`.
6. Stop the server cleanly and verify no process remains.

**Pass:** Versions match the manifest, readiness succeeds, `/info` is valid
JSON, and shutdown exits without corruption warnings.

**Evidence:** Version output, platform/architecture, installation method, and
sanitized health/info responses.

## CORE-002 - Produce, Consume, and Restart

**Purpose:** Verify the fundamental durable message workflow.

1. Start a fresh server.
2. Create topic `tester-events` with three partitions.
3. Produce at least three JSON messages with two different keys.
4. Consume the records and record partitions/offsets.
5. Restart the server using the same data directory.
6. Consume again from the recorded starting offset.
7. Delete the disposable topic or data directory.

**Pass:** Records remain readable after restart, keys and values are preserved,
and offsets do not move backward.

**Stop:** Any data loss, corruption message, server crash, or offset regression
is an `S0` report.

## SDK-001 - Language Quickstart

**Purpose:** Verify one official SDK’s documented happy path.

1. Record the SDK repository, package version, language/runtime version, and
   installation command.
2. Follow only that SDK’s published quickstart.
3. Create or select `tester-sdk-<language>`.
4. Produce and consume a keyed JSON record.
5. Exercise the documented health/close/dispose operation.

**Pass:** No undocumented setup is needed and the process exits cleanly.

## SDK-002 - Error and Reconnect Behavior

**Purpose:** Verify understandable errors and recovery.

1. Start a client while the server is unavailable.
2. Record the error type/message and whether the call is bounded.
3. Start the server and reconnect using the documented method.
4. Produce and consume a record.
5. Stop the server during an operation, restart it, and observe recovery.

**Pass:** Calls do not hang indefinitely, errors identify the failed operation,
and documented recovery succeeds.

## DESKTOP-001 - Native Application Lifecycle

**Purpose:** Verify installation, bundled sidecar lifecycle, and primary UI.

1. Install the signed package for the tester platform.
2. Launch the application and verify the server becomes ready.
3. Create a topic, produce a message, and consume it from the UI.
4. Change a non-destructive setting, restart the server, and verify it persists.
5. Quit the application and confirm the bundled server process exits.
6. Relaunch and confirm saved data remains available.

**Pass:** The UI never falls back to preview data, the sidecar is not orphaned,
and settings/data survive the expected restart.

## CONTAINER-001 - Docker Lifecycle

**Purpose:** Verify the published image and persistent volume behavior.

1. Pull the exact image digest from the manifest.
2. Start it with explicit Kafka/HTTP ports and a named volume.
3. Run `CORE-002`.
4. Recreate the container with the same volume.
5. Verify the record remains readable.

**Pass:** Image pulls without private credentials and volume persistence works.

## K8S-001 - Kubernetes Deployment

**Purpose:** Verify Helm/operator deployment in an isolated cluster.

1. Record Kubernetes, Helm, and operator versions.
2. Install the release-candidate chart into a new namespace.
3. Wait for readiness with the documented timeout.
4. Run `CORE-002` through the exposed service.
5. Upgrade one supported value and verify rollout.
6. Uninstall and confirm namespaced resources are removed.

**Pass:** Installation, readiness, upgrade, and cleanup match documentation.

## UPGRADE-001 - Upgrade and Rollback

**Purpose:** Verify persisted data across supported version transitions.

1. Install the approved previous version.
2. Produce durable test data and record offsets.
3. Upgrade to the release candidate without deleting data.
4. Verify reads and new writes.
5. Follow the approved rollback procedure if the manifest permits rollback.

**Pass:** Supported upgrades preserve data and documented rollback behavior is
accurate.

**Stop:** Never improvise a rollback when the manifest says it is unsupported.

## TERRAFORM-001 - Provider Lifecycle

**Purpose:** Verify the published Terraform provider against an approved
disposable Streamline environment.

1. Record Terraform and provider versions.
2. Initialize with `terraform init -lockfile=readonly`.
3. Configure the provider using the approved test environment instructions.
4. Create one disposable topic or equivalent low-risk resource.
5. Refresh and plan again; expect no unexplained drift.
6. Import the resource using the documented identifier.
7. Destroy it and verify the resource is removed.

**Pass:** Provider installation, create, read/refresh, import, and delete work
without local development overrides or unpublished binaries.

**Stop:** Never put credentials, state files, or private environment endpoints
in a public report.

## DOCS-001 - First-Time Documentation Journey

**Purpose:** Find confusing or missing instructions.

1. Start from the public installation page with no maintainer assistance.
2. Complete installation, first topic, first produce, and first consume.
3. Record every point where external knowledge or guessing was required.
4. Verify copied commands match the release candidate and current API routes.

**Pass:** A new user can finish the quickstart without private context.

## CLOUD-001 - Managed Control Plane

**Purpose:** Verify tenant isolation and durable provisioning in an approved
non-production cloud environment.

1. Create two disposable tenants with separate credentials.
2. Provision a cluster for each tenant.
3. Verify cross-tenant reads and mutations are rejected.
4. Create/delete a topic and user through the control plane.
5. Delete a cluster and observe `202` while deletion is pending.
6. Retry until deletion is confirmed and state is removed.

**Pass:** Tenant isolation holds, provider failures are surfaced, and deletion
is retry-safe without orphaning control-plane state.
