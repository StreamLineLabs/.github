#!/usr/bin/env bash
# Aggregate the [Unreleased] section of every repo's CHANGELOG.md into a
# single org-wide CHANGELOG. Designed to run weekly from a scheduled workflow.
#
# Usage:
#   .github/scripts/aggregate-changelog.sh                # write to stdout
#   .github/scripts/aggregate-changelog.sh --write        # update .github/CHANGELOG.md in place
#
# The output preserves any "## [vX.Y.Z]" historical sections already present in
# .github/CHANGELOG.md by replacing only the section between the
# `<!-- BEGIN ORG WEEKLY -->` and `<!-- END ORG WEEKLY -->` markers.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$SCRIPT_DIR/../.." && pwd)"
ORG_CHANGELOG="$SCRIPT_DIR/../CHANGELOG.md"

WRITE=false
[ "${1:-}" = "--write" ] && WRITE=true

REPOS=(
  streamline streamline-go-sdk streamline-python-sdk streamline-node-sdk
  streamline-java-sdk streamline-rust-sdk streamline-dotnet-sdk
  streamline-kotlin-sdk streamline-swift-sdk streamline-wasm-sdk
  streamline-operator terraform-provider-streamline streamline-deploy
  streamline-docs streamline-vscode streamline-desktop
  streamline-marketplace streamline-cloud homebrew-tap
)

# Extract the body between "## [Unreleased]" and the next "## " heading.
extract_unreleased() {
  local file="$1"
  [ -f "$file" ] || return 0
  awk '
    /^## \[Unreleased\]/ { inside = 1; next }
    inside && /^## / { inside = 0 }
    inside { print }
  ' "$file" | sed '/^[[:space:]]*$/d'
}

generate() {
  local week
  week="$(date -u +%G-W%V)"

  echo "# Streamline Weekly — $week"
  echo
  echo "_Auto-aggregated from each repository's \`CHANGELOG.md\` Unreleased section by"
  echo "\`.github/scripts/aggregate-changelog.sh\`. Edit only the per-repo CHANGELOGs._"
  echo

  local any=false
  for repo in "${REPOS[@]}"; do
    local cl="$WORKSPACE/$repo/CHANGELOG.md"
    [ -f "$cl" ] || continue
    local body
    body="$(extract_unreleased "$cl")"
    [ -z "$body" ] && continue
    any=true
    printf '## %s\n\n' "$repo"
    printf '%s\n\n' "$body"
  done

  if [ "$any" = false ]; then
    echo "_No unreleased changes across any repository this week._"
  fi
}

if [ "$WRITE" = false ]; then
  generate
  exit 0
fi

mkdir -p "$(dirname "$ORG_CHANGELOG")"
NEW_BODY="$(generate)"
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT

if [ -f "$ORG_CHANGELOG" ] && grep -q "<!-- BEGIN ORG WEEKLY -->" "$ORG_CHANGELOG"; then
  awk -v new="$NEW_BODY" '
    /<!-- BEGIN ORG WEEKLY -->/ { print; print new; skip = 1; next }
    /<!-- END ORG WEEKLY -->/   { skip = 0 }
    !skip { print }
  ' "$ORG_CHANGELOG" > "$TMP"
else
  {
    echo "# StreamlineLabs Org Changelog"
    echo
    echo "Aggregated weekly snapshot of unreleased changes across all repositories."
    echo "For per-repo history see each repo's own \`CHANGELOG.md\`."
    echo
    echo "<!-- BEGIN ORG WEEKLY -->"
    echo "$NEW_BODY"
    echo "<!-- END ORG WEEKLY -->"
    echo
    if [ -f "$ORG_CHANGELOG" ]; then
      echo "## Archive"
      echo
      cat "$ORG_CHANGELOG"
    fi
  } > "$TMP"
fi

mv "$TMP" "$ORG_CHANGELOG"
echo "Wrote $ORG_CHANGELOG"
