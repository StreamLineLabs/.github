#!/usr/bin/env bash
# Clone (or update) every StreamlineLabs repository into the parent directory
# in parallel. Idempotent — safe to re-run.
#
# Usage:
#   .github/scripts/clone-all.sh                # clone via HTTPS into ../
#   .github/scripts/clone-all.sh --ssh          # clone via SSH
#   .github/scripts/clone-all.sh --dir /path    # clone into a specific dir
#   .github/scripts/clone-all.sh --jobs 4       # cap parallelism
#   .github/scripts/clone-all.sh --dry-run      # print what would happen
#
# Exit codes:
#   0 = all repos cloned/updated successfully
#   1 = at least one repo failed (see logs)
#   2 = invalid usage

set -euo pipefail

ORG="streamlinelabs"
REPOS=(
  streamline
  streamline-go-sdk
  streamline-python-sdk
  streamline-node-sdk
  streamline-java-sdk
  streamline-rust-sdk
  streamline-dotnet-sdk
  streamline-kotlin-sdk
  streamline-swift-sdk
  streamline-wasm-sdk
  streamline-browser-sdk
  streamline-operator
  terraform-provider-streamline
  streamline-deploy
  streamline-docs
  streamline-vscode
  streamline-desktop
  streamline-marketplace
  streamline-cloud
  homebrew-tap
  .github
)

PROTOCOL="https"
TARGET_DIR=""
JOBS=8
DRY_RUN=false

while [ $# -gt 0 ]; do
  case "$1" in
    --ssh)      PROTOCOL="ssh" ;;
    --https)    PROTOCOL="https" ;;
    --dir)      TARGET_DIR="${2:?--dir requires a path}"; shift ;;
    --jobs)     JOBS="${2:?--jobs requires a number}"; shift ;;
    --dry-run)  DRY_RUN=true ;;
    -h|--help)
      sed -n '2,16p' "$0" | sed 's/^# \?//'
      exit 0
      ;;
    *)
      echo "error: unknown option: $1" >&2
      exit 2
      ;;
  esac
  shift
done

# Default target is the parent of .github/scripts/ -> i.e. the org workspace root.
if [ -z "$TARGET_DIR" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  TARGET_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
fi

mkdir -p "$TARGET_DIR"

repo_url() {
  local repo="$1"
  if [ "$PROTOCOL" = "ssh" ]; then
    echo "git@github.com:${ORG}/${repo}.git"
  else
    echo "https://github.com/${ORG}/${repo}.git"
  fi
}

clone_or_update() {
  local repo="$1"
  local dest="${TARGET_DIR}/${repo}"
  local url
  url="$(repo_url "$repo")"

  if [ -d "$dest/.git" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "[dry-run] update: $dest"
      return 0
    fi
    if git -C "$dest" fetch --quiet --prune origin >/dev/null 2>&1; then
      printf "  updated  %s\n" "$repo"
    else
      printf "  FAILED   %s (fetch)\n" "$repo" >&2
      return 1
    fi
  else
    if [ "$DRY_RUN" = true ]; then
      echo "[dry-run] clone:  $url -> $dest"
      return 0
    fi
    if git clone --quiet "$url" "$dest" >/dev/null 2>&1; then
      printf "  cloned   %s\n" "$repo"
    else
      printf "  FAILED   %s (clone)\n" "$repo" >&2
      return 1
    fi
  fi
}

export -f clone_or_update repo_url
export TARGET_DIR PROTOCOL ORG DRY_RUN

echo "Target directory: $TARGET_DIR"
echo "Protocol:         $PROTOCOL"
echo "Parallelism:      $JOBS"
echo ""

# Use xargs -P for portable parallelism (works on macOS + Linux).
# Track failures via a temp file (mapfile/wait approach is harder cross-platform).
FAIL_FILE="$(mktemp)"
trap 'rm -f "$FAIL_FILE"' EXIT
export FAIL_FILE

printf "%s\n" "${REPOS[@]}" \
  | xargs -P "$JOBS" -I{} bash -c 'clone_or_update "$@" || echo "{}" >> "$FAIL_FILE"' _ {}

if [ -s "$FAIL_FILE" ]; then
  echo ""
  echo "✗ Some repositories failed:" >&2
  sort -u "$FAIL_FILE" | sed 's/^/    /' >&2
  exit 1
fi

echo ""
echo "✓ All ${#REPOS[@]} repositories ready in $TARGET_DIR"
