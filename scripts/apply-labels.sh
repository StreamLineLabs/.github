#!/usr/bin/env bash
# Apply standard labels to all repos in the StreamlineLabs organization.
# Usage: ./apply-labels.sh <github-org>
# Requires: gh CLI authenticated

set -euo pipefail

ORG="${1:-streamlinelabs}"

REPOS=(
  ".github"
  "streamline"
  "streamline-java-sdk"
  "streamline-python-sdk"
  "streamline-go-sdk"
  "streamline-node-sdk"
  "streamline-browser-sdk"
  "streamline-rust-sdk"
  "streamline-dotnet-sdk"
  "streamline-kotlin-sdk"
  "streamline-swift-sdk"
  "streamline-wasm-sdk"
  "streamline-operator"
  "terraform-provider-streamline"
  "streamline-deploy"
  "streamline-docs"
  "streamline-vscode"
  "streamline-desktop"
  "streamline-cloud"
  "streamline-marketplace"
  "homebrew-tap"
)

# Label definitions: name|color|description
LABELS=(
  "good first issue|7057ff|Good for newcomers"
  "help wanted|008672|Extra attention is needed"
  "bug|d73a4a|Something isn't working"
  "enhancement|a2eeef|New feature or request"
  "documentation|0075ca|Improvements to documentation"
  "performance|e6c445|Performance related"
  "security|b60205|Security related"
  "testing|5319e7|Release-candidate and test feedback"
  "beta-feedback|7057ff|Feedback from beta and release-candidate testers"
  "severity: s0|7f0000|Stop testing: security, data loss, or unsafe release behavior"
  "severity: s1|d73a4a|Primary tester scenario is blocked"
  "severity: s2|fbca04|Important tester issue with a workaround"
  "severity: s3|c2e0c6|Minor tester usability or documentation issue"
  "breaking-change|d93f0b|Introduces a breaking change"
  "kafka-compat|c5def5|Kafka compatibility issue"
  "sdk|f9d0c4|SDK related"
  "infrastructure|d4c5f9|CI/CD, deployment, infrastructure"
  "protocol|1d76db|Kafka protocol implementation"
  "storage|bfd4f2|Storage engine related"
  "clustering|0e8a16|Clustering / Raft related"
  "connector|fbca04|Connector framework related"
  "edge|e99695|Edge / IoT related"
  "wontfix|ffffff|This will not be worked on"
  "duplicate|cfd3d7|This issue or PR already exists"
  "question|d876e3|Further information is requested"
  "priority: critical|b60205|Must fix immediately"
  "priority: high|d93f0b|Should fix before next release"
  "priority: medium|fbca04|Fix when possible"
  "priority: low|c2e0c6|Nice to have"
  "status: needs triage|ededed|Needs review and categorization"
  "status: in progress|0e8a16|Currently being worked on"
  "status: blocked|d73a4a|Blocked by external dependency"
)

for repo in "${REPOS[@]}"; do
  echo "=== $ORG/$repo ==="
  for label_def in "${LABELS[@]}"; do
    IFS='|' read -r name color description <<< "$label_def"
    echo "  Creating label: $name"
    gh label create "$name" \
      --repo "$ORG/$repo" \
      --color "$color" \
      --description "$description" \
      --force 2>/dev/null || echo "    (skipped or already exists)"
  done
  echo ""
done

echo "Done! Labels applied to ${#REPOS[@]} repositories."
