#!/usr/bin/env bash
# Verify that every Streamline repository declares the same version number.
# Exits 0 if all versions match the source-of-truth (streamline/Cargo.toml),
# 1 if there is any drift, 2 on usage / IO errors.
#
# Usage:
#   .github/scripts/check-version-lockstep.sh                # check
#   .github/scripts/check-version-lockstep.sh --expect 0.3.0 # check against explicit version
#   .github/scripts/check-version-lockstep.sh --json         # machine-readable output
#
# Designed to be invoked from CI (org-level workflow) and locally.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$SCRIPT_DIR/../.." && pwd)"

EXPECTED=""
JSON=false

while [ $# -gt 0 ]; do
  case "$1" in
    --expect) EXPECTED="${2:?--expect requires version}"; shift ;;
    --json)   JSON=true ;;
    -h|--help)
      sed -n '2,12p' "$0" | sed 's/^# \?//'
      exit 0
      ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

# ---- Extractors ---------------------------------------------------------------

# Extract `version = "X.Y.Z"` from a Cargo.toml [package] section (first match).
extract_cargo_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  awk -F'"' '
    /^\[package\]/           { in_pkg = 1; next }
    /^\[workspace\.package\]/ { in_pkg = 1; next }
    /^\[/                    { in_pkg = 0 }
    in_pkg && /^version[[:space:]]*=/ { print $2; exit }
  ' "$file"
}

extract_npm_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  # Tolerate trailing comma; do not depend on jq.
  grep -m1 '"version"' "$file" | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/'
}

extract_pyproject_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  awk -F'"' '/^version[[:space:]]*=/ { print $2; exit }' "$file"
}

extract_pom_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  # First <version> after <project> root, before the first <parent> or <dependencies>.
  awk '
    /<parent>/        { skip=1 }
    /<\/parent>/      { skip=0; next }
    /<dependencies>/  { exit }
    !skip && /<version>/ {
      line=$0
      sub(/.*<version>/, "", line)
      sub(/<\/version>.*/, "", line)
      gsub(/[[:space:]]/, "", line)
      print line
      exit
    }
  ' "$file"
}

extract_csproj_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  grep -m1 '<Version>' "$file" | sed -E 's/.*<Version>([^<]+)<\/Version>.*/\1/'
}

extract_helm_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  awk '/^version:/ { print $2; exit }' "$file"
}

extract_homebrew_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  local versions
  versions=$(grep -Eo 'releases/download/v[0-9]+\.[0-9]+\.[0-9]+' "$file" |
    sed -E 's#releases/download/v##' | sort -u)
  if [ "$(printf '%s\n' "$versions" | sed '/^$/d' | wc -l | tr -d ' ')" -ne 1 ]; then
    printf 'MIXED:%s\n' "$(printf '%s\n' "$versions" | paste -sd, -)"
    return
  fi
  printf '%s\n' "$versions"
}

extract_gradle_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  grep -m1 -E '^\s*version\s*=\s*"' "$file" | sed -E 's/.*"([^"]+)".*/\1/'
}

extract_swift_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  grep -m1 'streamlineSDKVersion' "$file" | sed -E 's/.*"([^"]+)".*/\1/'
}

extract_tf_version() {
  local file="$1"
  [ -f "$file" ] || return 1
  grep -m1 -E 'version\s+(string\s+)?=' "$file" | sed -E 's/.*"([^"]+)".*/\1/'
}

# ---- Targets table ------------------------------------------------------------
# Format: <name>|<extractor>|<file relative to WORKSPACE>
TARGETS=(
  "streamline|extract_cargo_version|streamline/Cargo.toml"
  "streamline-rust-sdk|extract_cargo_version|streamline-rust-sdk/Cargo.toml"
  "streamline-wasm-sdk|extract_cargo_version|streamline-wasm-sdk/Cargo.toml"
  "streamline-browser-sdk|extract_npm_version|streamline-browser-sdk/package.json"
  "streamline-operator|extract_cargo_version|streamline-operator/Cargo.toml"
  "streamline-cloud|extract_cargo_version|streamline-cloud/control-plane/Cargo.toml"
  "streamline-marketplace|extract_cargo_version|streamline-marketplace/Cargo.toml"
  "streamline-node-sdk|extract_npm_version|streamline-node-sdk/package.json"
  "streamline-vscode|extract_npm_version|streamline-vscode/package.json"
  "streamline-desktop|extract_npm_version|streamline-desktop/package.json"
  "streamline-docs|extract_npm_version|streamline-docs/package.json"
  "streamline-python-sdk|extract_pyproject_version|streamline-python-sdk/pyproject.toml"
  "streamline-java-sdk|extract_pom_version|streamline-java-sdk/pom.xml"
  "streamline-dotnet-sdk|extract_csproj_version|streamline-dotnet-sdk/src/Streamline.Client/Streamline.Client.csproj"
  "streamline-kotlin-sdk|extract_gradle_version|streamline-kotlin-sdk/build.gradle.kts"
  "streamline-swift-sdk|extract_swift_version|streamline-swift-sdk/Sources/StreamlineSDK/Configuration.swift"
  "streamline-deploy-helm|extract_helm_version|streamline-deploy/helm/streamline/Chart.yaml"
  "homebrew-tap|extract_homebrew_version|homebrew-tap/streamline.rb"
  "terraform-provider-streamline|extract_tf_version|terraform-provider-streamline/main.go"
)

# ---- Determine source-of-truth -----------------------------------------------
SOURCE_OF_TRUTH="$(extract_cargo_version "$WORKSPACE/streamline/Cargo.toml" || true)"
if [ -z "$SOURCE_OF_TRUTH" ]; then
  echo "error: could not read version from streamline/Cargo.toml" >&2
  exit 2
fi
EXPECTED="${EXPECTED:-$SOURCE_OF_TRUTH}"

# ---- Collect ------------------------------------------------------------------
declare -a ROWS=()
DRIFT=0
MISSING=0

for entry in "${TARGETS[@]}"; do
  IFS='|' read -r name fn rel <<<"$entry"
  file="$WORKSPACE/$rel"
  if [ ! -f "$file" ]; then
    ROWS+=("$name|MISSING|$rel")
    MISSING=$((MISSING + 1))
    continue
  fi
  version="$("$fn" "$file" 2>/dev/null || true)"
  if [ -z "$version" ]; then
    ROWS+=("$name|UNREADABLE|$rel")
    DRIFT=$((DRIFT + 1))
    continue
  fi
  if [ "$version" = "$EXPECTED" ]; then
    ROWS+=("$name|$version|OK")
  else
    ROWS+=("$name|$version|DRIFT")
    DRIFT=$((DRIFT + 1))
  fi
done

# ---- Output -------------------------------------------------------------------
if [ "$JSON" = true ]; then
  printf '{\n  "expected": "%s",\n  "drift": %d,\n  "missing": %d,\n  "items": [\n' \
    "$EXPECTED" "$DRIFT" "$MISSING"
  first=1
  for row in "${ROWS[@]}"; do
    IFS='|' read -r name version status <<<"$row"
    [ $first -eq 1 ] || printf ',\n'
    first=0
    printf '    {"repo":"%s","version":"%s","status":"%s"}' "$name" "$version" "$status"
  done
  printf '\n  ]\n}\n'
else
  printf '%-35s %-12s %s\n' "REPO" "VERSION" "STATUS"
  printf '%-35s %-12s %s\n' "----" "-------" "------"
  for row in "${ROWS[@]}"; do
    IFS='|' read -r name version status <<<"$row"
    printf '%-35s %-12s %s\n' "$name" "$version" "$status"
  done
  echo ""
  echo "Expected version: $EXPECTED  (source: streamline/Cargo.toml)"
  if [ $DRIFT -gt 0 ] || [ $MISSING -gt 0 ]; then
    echo "✗ drift=$DRIFT missing=$MISSING"
  else
    echo "✓ all repos in lockstep"
  fi
fi

[ $DRIFT -gt 0 ] && exit 1
exit 0
