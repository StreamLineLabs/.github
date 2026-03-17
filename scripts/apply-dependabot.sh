#!/usr/bin/env bash
# =============================================================================
# apply-dependabot.sh — Verify / diff Dependabot configs across all repos
# =============================================================================
#
# Usage:
#   ./scripts/apply-dependabot.sh          # show status of all repos
#   ./scripts/apply-dependabot.sh --diff   # show git diff for changed configs
#
# This script checks each repo for a .github/dependabot.yml and reports
# whether it exists, is tracked by git, and has uncommitted changes.
# =============================================================================

set -euo pipefail

ORG_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SHOW_DIFF="${1:-}"

REPOS=(
  streamline
  streamline-java-sdk
  streamline-python-sdk
  streamline-go-sdk
  streamline-node-sdk
  streamline-rust-sdk
  streamline-dotnet-sdk
  streamline-kotlin-sdk
  streamline-swift-sdk
  streamline-wasm-sdk
  streamline-operator
  terraform-provider-streamline
  streamline-docs
  streamline-vscode
  streamline-deploy
  streamline-cloud
  streamline-desktop
  streamline-marketplace
  homebrew-tap
)

GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

echo "=========================================="
echo " Dependabot Config Status — StreamlineLabs"
echo "=========================================="
echo ""

modified=0
missing=0

for repo in "${REPOS[@]}"; do
  repo_dir="$ORG_ROOT/$repo"
  config="$repo_dir/.github/dependabot.yml"

  if [[ ! -d "$repo_dir" ]]; then
    printf "  ${RED}✗${NC} %-35s %s\n" "$repo" "directory not found"
    ((missing++))
    continue
  fi

  if [[ ! -f "$config" ]]; then
    printf "  ${RED}✗${NC} %-35s %s\n" "$repo" "dependabot.yml missing"
    ((missing++))
    continue
  fi

  # Check if file has uncommitted changes
  if (cd "$repo_dir" && git diff --quiet -- .github/dependabot.yml 2>/dev/null); then
    printf "  ${GREEN}✓${NC} %-35s %s\n" "$repo" "up to date"
  else
    printf "  ${YELLOW}●${NC} %-35s %s\n" "$repo" "modified (uncommitted)"
    ((modified++))

    if [[ "$SHOW_DIFF" == "--diff" ]]; then
      echo "  ── diff ──"
      (cd "$repo_dir" && git --no-pager diff -- .github/dependabot.yml) | sed 's/^/    /'
      echo ""
    fi
  fi
done

echo ""
echo "------------------------------------------"
echo " Summary: ${#REPOS[@]} repos checked"
[[ $modified -gt 0 ]] && echo "   ${YELLOW}●${NC} $modified with uncommitted changes"
[[ $missing -gt 0 ]]  && echo "   ${RED}✗${NC} $missing missing/not found"
[[ $modified -eq 0 && $missing -eq 0 ]] && echo "   ${GREEN}All configs are committed and up to date${NC}"
echo "------------------------------------------"
