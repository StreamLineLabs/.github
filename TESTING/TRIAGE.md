# Tester Report Triage

## Severity

| Severity | Definition | Examples | Initial response |
|---|---|---|---|
| `S0` | Stop testing; security, data loss/corruption, or unsafe release behavior | Lost records after supported restart, tenant isolation bypass, leaked credential, unrecoverable upgrade | Immediately; pause affected cohort |
| `S1` | Primary scenario cannot complete and no reasonable workaround exists | Installation fails on a supported platform, server cannot start, produce/consume broken | Same business day |
| `S2` | Important defect with a documented workaround | One install path fails, reconnect requires restart, misleading error blocks diagnosis | Within 2 business days |
| `S3` | Minor usability, documentation, or polish issue | Typo, layout issue, unclear optional step | During test window |

Testers may suggest severity, but maintainers assign the final value.

## Triage States

1. `new` - report received, not yet reproduced.
2. `needs-info` - required environment or reproduction evidence is missing.
3. `confirmed` - reproduced or supported by sufficient evidence.
4. `duplicate` - linked to the canonical issue.
5. `fix-in-progress` - owner assigned.
6. `ready-to-retest` - fix is available in a named build.
7. `verified` - original tester or independent tester confirmed the fix.
8. `deferred` - accepted but not release-blocking; rationale recorded.

## Triage Checklist

- Confirm the release candidate and scenario ID.
- If a credential or secret is exposed, revoke or rotate it immediately before
  editing the report. Then remove the content, notify the security team, and
  contact GitHub Support when history, notifications, or caches may retain it.
- Reproduce in a clean environment when feasible.
- Determine whether the finding is a regression.
- Link affected repositories and public contracts.
- Assign one owner and one target milestone.
- State whether a retest build exists and how to obtain it.
- Never ask a tester to use an unversioned `latest` artifact.

## Release Decision

The test window may close only when:

- No open `S0` issue remains.
- Every `S1` issue is fixed and independently retested, or the release is
  explicitly cancelled.
- Required environment and SDK coverage in [MATRIX.md](MATRIX.md) is complete.
- All assigned release-blocking scenarios have at least two independent passes.
- Upgrade and rollback results match the release policy.
- Known `S2`/`S3` issues are published with workarounds or deferral rationale.
- Artifact versions, checksums, docs, and release notes agree.

## Daily Maintainer Update

During active testing publish:

- Current release candidate identifier.
- New known issues and fixed issues.
- Scenarios or platforms temporarily paused.
- Retest requests with exact build identifiers.
- Coverage still needed.
