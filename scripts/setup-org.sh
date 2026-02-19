#!/usr/bin/env bash
# Master setup script for StreamlineLabs GitHub organization
# Runs all operational scripts to configure the GitHub org.
#
# Usage: ./setup-org.sh [--dry-run]
# Requires: gh CLI authenticated with org admin permissions
#
# This script:
# 1. Sets topic tags on all repos
# 2. Enables GitHub Discussions on the core repo
# 3. Creates good-first-issue labels and issues
# 4. Prints instructions for manual social preview uploads

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DRY_RUN="${1:-}"

echo "╔══════════════════════════════════════════╗"
echo "║   StreamlineLabs Organization Setup      ║"
echo "╚══════════════════════════════════════════╝"
echo ""

# Check gh CLI
if ! command -v gh &>/dev/null; then
    echo "❌ gh CLI not found. Install: https://cli.github.com/"
    exit 1
fi

echo "Authenticated as: $(gh auth status 2>&1 | grep 'Logged in' | head -1 || echo 'unknown')"
echo ""

# Step 1: Topic tags
echo "━━━ Step 1/4: Setting topic tags ━━━"
if [ "$DRY_RUN" = "--dry-run" ]; then
    echo "[DRY RUN] Would set topic tags on all repos"
else
    bash "$SCRIPT_DIR/set-topic-tags.sh"
fi
echo ""

# Step 2: Enable Discussions
echo "━━━ Step 2/4: Enabling Discussions ━━━"
if [ "$DRY_RUN" = "--dry-run" ]; then
    echo "[DRY RUN] Would enable Discussions on streamline repo"
else
    bash "$SCRIPT_DIR/enable-discussions.sh"
fi
echo ""

# Step 3: Good first issues
echo "━━━ Step 3/4: Creating good-first-issues ━━━"
if [ "$DRY_RUN" = "--dry-run" ]; then
    DRY_RUN=1 bash "$SCRIPT_DIR/create-good-first-issues.sh"
else
    bash "$SCRIPT_DIR/create-good-first-issues.sh"
fi
echo ""

# Step 4: Social previews
echo "━━━ Step 4/4: Social preview images ━━━"
bash "$SCRIPT_DIR/upload-social-previews.sh"
echo ""

echo "╔══════════════════════════════════════════╗"
echo "║   Setup complete!                        ║"
echo "║                                          ║"
echo "║   Automated:                             ║"
echo "║   ✅ Topic tags set                      ║"
echo "║   ✅ Discussions enabled                 ║"
echo "║   ✅ Good-first-issues created           ║"
echo "║                                          ║"
echo "║   Manual (see instructions above):       ║"
echo "║   📷 Upload social preview images        ║"
echo "╚══════════════════════════════════════════╝"
