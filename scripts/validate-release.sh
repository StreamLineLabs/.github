#!/usr/bin/env bash
set -euo pipefail

# Pre-Release Validation Script
#
# Verifies all repos are ready for a release. Run from the org root directory.
#
# Usage:
#   .github/scripts/validate-release.sh [version]
#   .github/scripts/validate-release.sh 0.3.0

VERSION="${1:-}"
PASS=0
FAIL=0
WARN=0

check() {
    local name="$1" result="$2"
    if [ "$result" = "ok" ]; then
        echo "  ✅ $name"
        PASS=$((PASS+1))
    elif [ "$result" = "warn" ]; then
        echo "  ⚠️  $name"
        WARN=$((WARN+1))
    else
        echo "  ❌ $name — $result"
        FAIL=$((FAIL+1))
    fi
}

echo "╔════════════════════════════════════════════════════╗"
echo "║  Streamline Pre-Release Validation                ║"
[ -n "$VERSION" ] && echo "║  Target version: $VERSION"
echo "╚════════════════════════════════════════════════════╝"
echo ""

# ── 1. Git Status ──────────────────────────────────────
echo "📋 Git Status"
for repo in */; do
    repo_name="${repo%/}"
    dirty=$(cd "$repo" && git status --porcelain 2>/dev/null | wc -l | tr -d ' ')
    if [ "$dirty" -gt 0 ]; then
        check "$repo_name: clean working tree" "$dirty uncommitted files"
    else
        check "$repo_name: clean working tree" "ok"
    fi
done

# ── 2. Quality Gates ──────────────────────────────────
echo ""
echo "🔒 Quality Gates"
for repo in */; do
    repo_name="${repo%/}"
    test -f "$repo/.github/workflows/codeql.yml" && check "$repo_name: CodeQL" "ok" || check "$repo_name: CodeQL" "missing"
done

# ── 3. CHANGELOG ──────────────────────────────────────
echo ""
echo "📝 CHANGELOGs"
for repo in */; do
    repo_name="${repo%/}"
    if [ -f "$repo/CHANGELOG.md" ]; then
        if head -6 "$repo/CHANGELOG.md" | grep -q "Keep a Changelog"; then
            if grep -q "\[Unreleased\]" "$repo/CHANGELOG.md"; then
                check "$repo_name: CHANGELOG format + [Unreleased]" "ok"
            else
                check "$repo_name: CHANGELOG format + [Unreleased]" "missing [Unreleased] section"
            fi
        else
            check "$repo_name: CHANGELOG format" "not Keep a Changelog format"
        fi
    else
        check "$repo_name: CHANGELOG" "missing CHANGELOG.md"
    fi
done

# ── 4. Version Alignment ─────────────────────────────
if [ -n "$VERSION" ]; then
    echo ""
    echo "🔢 Version Alignment (target: $VERSION)"
    for repo in */; do
        repo_name="${repo%/}"
        ver=""
        for f in "$repo/Cargo.toml" "$repo/package.json" "$repo/pyproject.toml"; do
            if [ -f "$f" ]; then
                ver=$(grep -m1 -oE '"?version"?\s*[:=]\s*"?[0-9]+\.[0-9]+\.[0-9]+' "$f" 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
                [ -n "$ver" ] && break
            fi
        done
        if [ -z "$ver" ]; then
            check "$repo_name: version" "warn"
        elif [ "$ver" = "$VERSION" ]; then
            check "$repo_name: version $ver" "ok"
        else
            check "$repo_name: version $ver (expected $VERSION)" "version mismatch"
        fi
    done
fi

# ── 5. License & Security ────────────────────────────
echo ""
echo "🛡️ License & Security"
for repo in */; do
    repo_name="${repo%/}"
    test -f "$repo/LICENSE" && check "$repo_name: LICENSE" "ok" || check "$repo_name: LICENSE" "missing"
done

# ── Summary ──────────────────────────────────────────
echo ""
echo "════════════════════════════════════════════════════"
echo "Results: $PASS passed, $WARN warnings, $FAIL failed"
if [ "$FAIL" -eq 0 ]; then
    echo "🎉 All checks passed! Ready for release."
    exit 0
else
    echo "⚠️  $FAIL issue(s) must be resolved before release."
    exit 1
fi
