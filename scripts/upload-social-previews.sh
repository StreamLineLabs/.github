#!/usr/bin/env bash
# Upload social preview images for all StreamlineLabs repositories
# Usage: ./upload-social-previews.sh
# Requires: gh CLI authenticated with repo admin permissions
#
# Note: GitHub doesn't have a REST API for social previews.
# This script provides instructions and a curl-based workaround.

set -euo pipefail

ORG="streamlinelabs"
IMG_DIR="$(cd "$(dirname "$0")/../social-previews" && pwd)"

echo "=== Social Preview Upload ==="
echo ""
echo "Image directory: $IMG_DIR"
echo ""

if [ ! -d "$IMG_DIR" ]; then
    echo "❌ Social preview directory not found: $IMG_DIR"
    echo "Run the PNG generator first."
    exit 1
fi

echo "GitHub does not support social preview upload via REST API."
echo "You must upload manually for each repo:"
echo ""

for png in "$IMG_DIR"/*.png; do
    repo_name=$(basename "$png" .png)
    echo "  📷 $repo_name"
    echo "     → https://github.com/$ORG/$repo_name/settings"
    echo "     → Upload: $png"
    echo ""
done

echo "Steps for each repo:"
echo "  1. Open the Settings URL above"
echo "  2. Scroll to 'Social preview'"
echo "  3. Click 'Edit' → 'Upload an image'"
echo "  4. Select the corresponding .png file"
echo "  5. Click 'Save'"
echo ""
echo "Tip: Open all URLs at once:"
echo ""
for png in "$IMG_DIR"/*.png; do
    repo_name=$(basename "$png" .png)
    echo "  open https://github.com/$ORG/$repo_name/settings"
done

echo ""
echo "Note: streamline-kotlin-sdk, streamline-swift-sdk, and streamline-desktop"
echo "will need social preview images once they are published to GitHub."
