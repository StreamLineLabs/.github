#!/usr/bin/env bash
set -euo pipefail

# SDK Version Sync Script
#
# Updates the version number across all Streamline repos simultaneously.
#
# Usage:
#   .github/scripts/sync-version.sh 0.3.0
#   .github/scripts/sync-version.sh 0.3.0 --dry-run

VERSION="${1:?Usage: $0 <version> [--dry-run]}"
DRY_RUN=false
[ "${2:-}" = "--dry-run" ] && DRY_RUN=true

echo "Syncing version to $VERSION across all repos"
[ "$DRY_RUN" = true ] && echo "(dry-run mode — no files will be modified)"
echo ""

update_file() {
    local file="$1" pattern="$2" replacement="$3"
    if [ ! -f "$file" ]; then return; fi
    if [ "$DRY_RUN" = true ]; then
        echo "  would update: $file"
        return
    fi
    if grep -q "$pattern" "$file" 2>/dev/null; then
        sed -i.bak "s/$pattern/$replacement/" "$file" && rm -f "$file.bak"
        echo "  updated: $file"
    fi
}

# Core server
echo "📦 streamline/"
update_file "streamline/Cargo.toml" \
    '^version = "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version = \"$VERSION\""

# Rust SDK
echo "📦 streamline-rust-sdk/"
update_file "streamline-rust-sdk/Cargo.toml" \
    '^version = "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version = \"$VERSION\""

# WASM SDK
echo "📦 streamline-wasm-sdk/"
update_file "streamline-wasm-sdk/Cargo.toml" \
    '^version = "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version = \"$VERSION\""

# Operator
echo "📦 streamline-operator/"
update_file "streamline-operator/Cargo.toml" \
    '^version = "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version = \"$VERSION\""

# Marketplace
echo "📦 streamline-marketplace/"
update_file "streamline-marketplace/Cargo.toml" \
    "^version = \"[0-9]*\.[0-9]*\.[0-9]*\"" \
    "version = \"$VERSION\""

# Python SDK
echo "📦 streamline-python-sdk/"
update_file "streamline-python-sdk/pyproject.toml" \
    '^version = "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version = \"$VERSION\""

# Node.js SDK
echo "📦 streamline-node-sdk/"
update_file "streamline-node-sdk/package.json" \
    '"version": "[0-9]*\.[0-9]*\.[0-9]*"' \
    "\"version\": \"$VERSION\""

# .NET SDK
echo "📦 streamline-dotnet-sdk/"
for csproj in streamline-dotnet-sdk/src/*/*.csproj; do
    update_file "$csproj" \
        "<Version>[0-9]*\.[0-9]*\.[0-9]*</Version>" \
        "<Version>$VERSION</Version>"
done

# Java SDK (pom.xml — parent)
echo "📦 streamline-java-sdk/"
update_file "streamline-java-sdk/pom.xml" \
    "<version>[0-9]*\.[0-9]*\.[0-9]*-SNAPSHOT</version>" \
    "<version>$VERSION-SNAPSHOT</version>"

# VS Code extension
echo "📦 streamline-vscode/"
update_file "streamline-vscode/package.json" \
    '"version": "[0-9]*\.[0-9]*\.[0-9]*"' \
    "\"version\": \"$VERSION\""

# Cloud control plane
echo "📦 streamline-cloud/"
update_file "streamline-cloud/control-plane/Cargo.toml" \
    '^version = "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version = \"$VERSION\""

# Homebrew formula
echo "📦 homebrew-tap/"
update_file "homebrew-tap/streamline.rb" \
    'version "[0-9]*\.[0-9]*\.[0-9]*"' \
    "version \"$VERSION\""

echo ""
echo "✅ Version sync complete: $VERSION"
[ "$DRY_RUN" = true ] && echo "(no files were actually modified)"
