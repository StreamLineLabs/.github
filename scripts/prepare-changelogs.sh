#!/usr/bin/env bash
set -euo pipefail

# CHANGELOG Release Preparation
#
# Converts [Unreleased] sections to a dated release version across all repos.
#
# Usage:
#   .github/scripts/prepare-changelogs.sh 0.3.0
#   .github/scripts/prepare-changelogs.sh 0.3.0 --dry-run

VERSION="${1:?Usage: $0 <version> [--dry-run]}"
DRY_RUN=false
[ "${2:-}" = "--dry-run" ] && DRY_RUN=true
DATE=$(date +%Y-%m-%d)

echo "Preparing CHANGELOGs for v$VERSION ($DATE)"
[ "$DRY_RUN" = true ] && echo "(dry-run mode)"
echo ""

for repo in */; do
    file="$repo/CHANGELOG.md"
    [ -f "$file" ] || continue

    if grep -q "\[Unreleased\]" "$file"; then
        if [ "$DRY_RUN" = true ]; then
            echo "  would update: $file"
        else
            # Replace [Unreleased] with version+date, add new [Unreleased] above
            sed -i.bak "s/## \[Unreleased\]/## [Unreleased]\n\n## [$VERSION] - $DATE/" "$file"
            rm -f "$file.bak"
            echo "  ✅ ${repo%/}: [Unreleased] → [$VERSION] - $DATE"
        fi
    else
        echo "  ⏭️  ${repo%/}: no [Unreleased] section"
    fi
done

echo ""
echo "Done. Review changes, then commit with:"
echo "  git add */CHANGELOG.md && git commit -m 'chore: prepare CHANGELOGs for v$VERSION'"
