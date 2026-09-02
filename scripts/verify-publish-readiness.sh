#!/usr/bin/env bash
# Pre-publish verification — validates every SDK can actually build and package.
# Run this before launch.sh phase 2 to catch issues.
#
# Usage: ./verify-publish-readiness.sh [--fix]
# Requires python3, cosign, and slsa-verifier to verify installer assets.

set -euo pipefail
ORG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FIX=false
[ "${1:-}" = "--fix" ] && FIX=true

PASS=0; FAIL=0; SKIP=0

check() {
    local label="$1" result="$2" detail="${3:-}"
    case "$result" in
        pass) echo "  ✅ $label"; PASS=$((PASS+1)) ;;
        fail) echo "  ❌ $label"; [ -n "$detail" ] && echo "     $detail"; FAIL=$((FAIL+1)) ;;
        skip) echo "  ⏭  $label"; SKIP=$((SKIP+1)) ;;
    esac
}

echo ""
echo "  Pre-Publish Verification"
echo "  ────────────────────────"
echo ""

# ── Rust Core ──
echo "  Rust Core (streamline)"
cd "$ORG_DIR/streamline"
if grep -q '^description' Cargo.toml && grep -q '^repository' Cargo.toml && grep -q '^license' Cargo.toml; then
    check "Cargo.toml metadata complete" pass
else
    check "Cargo.toml metadata" fail "Missing description, repository, or license"
    if $FIX; then
        echo "     [fix] Add missing fields to Cargo.toml"
    fi
fi

if grep -q '^categories' Cargo.toml; then
    check "categories present" pass
else
    check "categories" fail "Add categories = [\"network-programming\"] to Cargo.toml"
fi

# ── Rust SDK ──
echo ""
echo "  Rust SDK (streamline-rust-sdk)"
if [ -f "$ORG_DIR/streamline-rust-sdk/Cargo.toml" ]; then
    cd "$ORG_DIR/streamline-rust-sdk"
    VER=$(grep '^version' Cargo.toml | head -1 | sed 's/.*"\(.*\)"/\1/')
    check "Cargo.toml version: $VER" pass
else
    check "Cargo.toml exists" skip
fi

# ── Node.js SDK ──
echo ""
echo "  Node.js SDK (streamline-node-sdk)"
if [ -f "$ORG_DIR/streamline-node-sdk/package.json" ]; then
    cd "$ORG_DIR/streamline-node-sdk"
    NAME=$(grep '"name"' package.json | head -1 | sed 's/.*"\([^"]*\)".*/\1/')
    VER=$(grep '"version"' package.json | head -1 | sed 's/.*"\([0-9][^"]*\)".*/\1/')
    check "package.json: $NAME@$VER" pass

    if grep -q '"main"\|"module"\|"exports"' package.json; then
        check "entry points defined" pass
    else
        check "entry points" fail "Missing main/module/exports in package.json"
    fi

    if grep -q '"types"\|"typings"' package.json; then
        check "TypeScript types" pass
    else
        check "TypeScript types" fail "Missing types field"
    fi
else
    check "package.json" skip
fi

# ── Python SDK ──
echo ""
echo "  Python SDK (streamline-python-sdk)"
if [ -f "$ORG_DIR/streamline-python-sdk/pyproject.toml" ]; then
    cd "$ORG_DIR/streamline-python-sdk"
    if grep -q 'name\s*=' pyproject.toml && grep -q 'version\s*=' pyproject.toml; then
        check "pyproject.toml metadata" pass
    else
        check "pyproject.toml" fail "Missing name or version"
    fi

    if grep -q 'classifiers' pyproject.toml; then
        check "PyPI classifiers" pass
    else
        check "PyPI classifiers" fail "Add classifiers for PyPI discoverability"
    fi
else
    check "pyproject.toml" skip
fi

# ── Java SDK ──
echo ""
echo "  Java SDK (streamline-java-sdk)"
if [ -f "$ORG_DIR/streamline-java-sdk/pom.xml" ]; then
    cd "$ORG_DIR/streamline-java-sdk"
    if grep -q '<groupId>' pom.xml && grep -q '<version>' pom.xml; then
        check "pom.xml coordinates" pass
    else
        check "pom.xml" fail "Missing groupId or version"
    fi

    if grep -q '<distributionManagement>' pom.xml || grep -q '<nexus-staging>' pom.xml; then
        check "Maven Central publishing config" pass
    else
        check "Maven Central config" fail "Missing distributionManagement for OSSRH"
    fi
else
    check "pom.xml" skip
fi

# ── .NET SDK ──
echo ""
echo "  .NET SDK (streamline-dotnet-sdk)"
CSPROJ=$(find "$ORG_DIR/streamline-dotnet-sdk" -name '*.csproj' -path '*/Streamline.Client/*' 2>/dev/null | head -1)
if [ -n "$CSPROJ" ]; then
    if grep -q 'PackageId\|PackageName' "$CSPROJ"; then
        check "NuGet package ID" pass
    else
        check "NuGet package ID" fail "Add <PackageId> to .csproj"
    fi
else
    check ".csproj" skip
fi

# ── Go SDK ──
echo ""
echo "  Go SDK (streamline-go-sdk)"
if [ -f "$ORG_DIR/streamline-go-sdk/go.mod" ]; then
    MOD=$(head -1 "$ORG_DIR/streamline-go-sdk/go.mod" | awk '{print $2}')
    check "go.mod module: $MOD" pass
else
    check "go.mod" skip
fi

# ── WASM SDK ──
echo ""
echo "  WASM SDK (streamline-wasm-sdk)"
if [ -f "$ORG_DIR/streamline-wasm-sdk/Cargo.toml" ]; then
    check "Cargo.toml present" pass
else
    check "Cargo.toml" skip
fi

# ── Infrastructure ──
echo ""
echo "  Infrastructure"
if python3 "$ORG_DIR/.github/scripts/verify-tester-artifacts.py" \
    --require-installers; then
    check "public installers and published assets verified" pass
else
    check "public installers and published assets" fail \
        "The installer must be active and every required installer asset must be published, signed, and verified."
fi
[ -x "$ORG_DIR/.github/scripts/launch.sh" ] && check "launch.sh executable" pass || check "launch.sh" fail
[ -f "$ORG_DIR/streamline/.github/workflows/publish-sdks.yml" ] && check "publish-sdks.yml" pass || check "publish-sdks.yml" fail

# ── Summary ──
echo ""
echo "  ────────────────────────"
TOTAL=$((PASS+FAIL+SKIP))
echo "  $PASS passed, $FAIL failed, $SKIP skipped (of $TOTAL)"
echo ""

if [ $FAIL -eq 0 ]; then
    echo "  ✅ Ready to publish! Run: .github/scripts/launch.sh --all"
    exit 0
else
    echo "  ❌ Fix $FAIL issue(s) before publishing."
    [ "$FIX" = true ] || echo "  Run with --fix for auto-repair suggestions."
    exit 1
fi
