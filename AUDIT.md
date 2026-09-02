# Clean Code and SRP Audit

## Summary

- **Highest-leverage split:** move the embedded Python parity engine out of `scripts/check-sdk-parity.sh`; YAML parsing, repository scanning, policy evaluation, and reporting currently change for different actors.
- Organization version and shared-route contracts are now executable, scheduled, and cover the previously omitted Browser SDK.
- The declared SDK parity contract is not green: 24 required features are currently missing according to repository markers, so no behavior refactor is safe on this branch.
- `scripts/launch.sh` combines release readiness, repository mutation, workflow dispatch, tagging, labels, issues, and organization settings; credentialed/destructive behavior prevents local characterization.
- Governance content files are cohesive policy documents and are not split merely because the repository spans many topics.

## Findings

| ID | Location | Category | Severity | Actors in conflict | Cost | Size | Behavior risk |
|---|---|---|---|---|---|---|---|
| ORG-SRP-1 | `scripts/check-sdk-parity.sh` | SRP | P1 | Feature-policy owners, YAML/schema maintainers, source scanners, and CI/report consumers | Shell argument handling wraps a large embedded Python parser/evaluator/reporter. A parity schema or output change edits the same file as repository scanning. Split into `check-sdk-parity.py` plus a minimal shell/CI entry point after the declared gaps are resolved. | M | Medium |
| ORG-SRP-2 | `scripts/launch.sh` | SRP | P1 | Release engineering, Git tag owners, workflow operators, community managers, and organization administrators | One phase script can trigger workflows, push tags, mutate labels/issues, and change discussions. A failure or credential change in one actor risks unrelated launch steps. Split into independently approved release/community/admin commands only with disposable-org tests. | L | High |
| ORG-SRP-3 | `scripts/clone-all.sh` | SRP | P2 | Workspace bootstrap and concurrent Git orchestration | Protocol selection, repository inventory, update policy, concurrency, and failure aggregation share one script. The inventory is a real shared decision, but worker execution can be extracted only if parallel failure tests justify it. | M | Medium |
| ORG-CC-1 | `parity.yml` / `parity-markers.txt` | Contract drift | P1 | SDK maintainers | The required-feature declaration currently exceeds observed implementations/markers by 24 items. Either implementations, markers, or policy are wrong; silently weakening requirements would hide real drift. | M | High |
| ORG-CC-2 | `scripts/version-contract.py` plus shell wrappers | Shared contract | Resolved | Release/version policy | The 20 authoritative repositories and the broader synchronization surfaces now share one declarative Python contract. Self-tests cover missing Go/.NET authorities, dry-run behavior, idempotence, missing expected edits, and preservation of historical files. | S | Low |
| ORG-CC-3 | Cross-repo workflow triggers | External coordination | P2 | Repository maintainers | Sibling changes cannot directly trigger this repository’s workflow without dispatch/reusable-workflow adoption. Weekly schedule and `contract-changed` dispatch provide coverage, but repos must opt into immediate dispatch. | S | Medium |

## Ordered Refactor Sequence

1. Review every required parity gap and classify it as implementation missing, marker stale, or policy incorrect.
2. Make the required parity gate green without weakening approved requirements.
3. Add parser/evaluator fixture tests and move the embedded Python engine into `check-sdk-parity.py`.
4. Create a disposable test organization/repository set for launch automation.
5. Split `launch.sh` by release, community, and organization-admin actors.

## Deferred

- SDK parity engine extraction is blocked by the red required-feature baseline.
- Launch automation refactoring requires credentials and a disposable remote; local dry runs cannot characterize GitHub side effects.
- Immediate cross-repo dispatch must be adopted by each sibling repository or implemented through an approved organization GitHub App.

## Out of Scope

- Governance policies, release requirements, feature requirements, repository names, and public workflow interfaces are not changed.
- No required parity item is downgraded merely to make CI green.
- Policy markdown remains organized by human governance concern rather than code-oriented module rules.
