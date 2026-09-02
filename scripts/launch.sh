#!/usr/bin/env bash
# Streamline Public Launch Automation
#
# Executes Phases 1-4 of LAUNCH_CHECKLIST.md:
#   Phase 1: Registry readiness verification
#   Phase 2: Publish SDKs (via publish-sdks.yml)
#   Phase 3: Community activation (labels, issues, discussions)
#   Phase 4: Testcontainers submission
#
# Usage:
#   ./launch.sh --phase 1       # Verify only (dry run)
#   ./launch.sh --phase 2       # Publish SDKs
#   ./launch.sh --phase 3       # Activate community
#   ./launch.sh --all           # Run all phases
#   ./launch.sh --all --dry-run # Verify everything without publishing
#
# Prerequisites: gh CLI authenticated; npm/cargo/twine/dotnet plus
# python3/cosign/slsa-verifier installed.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORG_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
ORG="streamlinelabs"
DRY_RUN=false
PHASE=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --phase) PHASE="$2"; shift 2 ;;
        --all) PHASE="all"; shift ;;
        --dry-run) DRY_RUN=true; shift ;;
        *) echo "Unknown: $1"; exit 1 ;;
    esac
done

[ -z "$PHASE" ] && { echo "Usage: $0 --phase <1|2|3|4|all> [--dry-run]"; exit 1; }

log() { echo "$(date +%H:%M:%S) [launch] $*"; }
ok()  { echo "  ✅ $*"; }
fail(){ echo "  ❌ $*"; }
warn(){ echo "  ⚠️  $*"; }

# ─── Phase 1: Registry Readiness ──────────────────────────────────────────────
phase1() {
    log "Phase 1: Registry Readiness Verification"
    local errors=0

    # Check Rust SDK
    log "Checking Rust SDK..."
    if [ -f "$ORG_DIR/streamline/Cargo.toml" ]; then
        local ver
        ver=$(grep '^version' "$ORG_DIR/streamline/Cargo.toml" | head -1 | sed 's/.*"\(.*\)"/\1/')
        ok "streamline crate version: $ver"
        grep -q 'description' "$ORG_DIR/streamline/Cargo.toml" && ok "description present" || { fail "missing description"; errors=$((errors+1)); }
        grep -q 'repository' "$ORG_DIR/streamline/Cargo.toml" && ok "repository present" || { fail "missing repository"; errors=$((errors+1)); }
        grep -q 'license' "$ORG_DIR/streamline/Cargo.toml" && ok "license present" || { fail "missing license"; errors=$((errors+1)); }
    else
        fail "streamline/Cargo.toml not found"; errors=$((errors+1))
    fi

    # Check Node SDK
    log "Checking Node.js SDK..."
    if [ -f "$ORG_DIR/streamline-node-sdk/package.json" ]; then
        local nver
        nver=$(grep '"version"' "$ORG_DIR/streamline-node-sdk/package.json" | head -1 | sed 's/.*"\([0-9][^"]*\)".*/\1/')
        ok "npm package version: $nver"
    else
        fail "package.json not found"; errors=$((errors+1))
    fi

    # Check Python SDK
    log "Checking Python SDK..."
    if [ -f "$ORG_DIR/streamline-python-sdk/pyproject.toml" ]; then
        ok "pyproject.toml present"
    else
        fail "pyproject.toml not found"; errors=$((errors+1))
    fi

    # Check Java SDK
    log "Checking Java SDK..."
    if [ -f "$ORG_DIR/streamline-java-sdk/pom.xml" ]; then
        ok "pom.xml present"
    else
        fail "pom.xml not found"; errors=$((errors+1))
    fi

    # Check .NET SDK
    log "Checking .NET SDK..."
    local csproj
    csproj=$(find "$ORG_DIR/streamline-dotnet-sdk" -name '*.csproj' -path '*/Streamline.Client/*' 2>/dev/null | head -1)
    if [ -n "$csproj" ]; then
        ok "csproj found: $(basename "$csproj")"
    else
        warn ".NET csproj not found at expected path"
    fi

    # Check Go SDK
    log "Checking Go SDK..."
    if [ -f "$ORG_DIR/streamline-go-sdk/go.mod" ]; then
        ok "go.mod present"
    else
        fail "go.mod not found"; errors=$((errors+1))
    fi

    # Check the installer itself and the signed assets it will expose. A
    # placeholder install.sh that exits immediately is a blocker, not evidence
    # of readiness, and a populated manifest is not trusted until the artifacts
    # have actually been downloaded and verified.
    log "Checking public installers and published assets..."
    if python3 "$SCRIPT_DIR/verify-tester-artifacts.py" --require-installers; then
        ok "public installers and published assets verified"
    else
        fail "public installers are disabled, unpublished, or unverified"
        errors=$((errors+1))
    fi

    # Check CI workflows
    log "Checking CI workflows..."
    local workflows=("publish-sdks.yml" "release-gate.yml" "sdk-conformance.yml" "lts.yml" "compatibility.yml" "publish-benchmarks.yml")
    for w in "${workflows[@]}"; do
        [ -f "$ORG_DIR/streamline/.github/workflows/$w" ] && ok "$w" || { fail "missing $w"; errors=$((errors+1)); }
    done

    echo ""
    if [ $errors -eq 0 ]; then
        log "✅ Phase 1 PASSED — all registries ready"
    else
        log "❌ Phase 1 FAILED — $errors issue(s) found"
    fi
    return $errors
}

# ─── Phase 2: Publish SDKs ───────────────────────────────────────────────────
phase2() {
    log "Phase 2: SDK Publication"

    if [ "$DRY_RUN" = true ]; then
        log "DRY RUN — would trigger publish-sdks.yml"
        echo "  gh workflow run publish-sdks.yml -f version=0.2.0 -f dry_run=false"
        return 0
    fi

    log "Triggering publish-sdks.yml..."
    gh workflow run publish-sdks.yml \
        --repo "$ORG/streamline" \
        -f version=0.2.0 \
        -f dry_run=false 2>/dev/null && ok "Workflow triggered" || warn "Could not trigger (may need manual run)"

    log "Publishing Go module tag..."
    cd "$ORG_DIR/streamline-go-sdk"
    git tag v0.2.0 2>/dev/null && git push origin v0.2.0 2>/dev/null && ok "Go tag pushed" || warn "Go tag may already exist"
    cd "$ORG_DIR"

    ok "Phase 2 complete — monitor workflow at github.com/$ORG/streamline/actions"
}

# ─── Phase 3: Community Activation ───────────────────────────────────────────
phase3() {
    log "Phase 3: Community Activation"

    if [ "$DRY_RUN" = true ]; then
        log "DRY RUN — would run community scripts"
        echo "  .github/scripts/apply-labels.sh"
        echo "  .github/scripts/create-good-first-issues.sh"
        echo "  gh repo edit $ORG/streamline --enable-discussions"
        return 0
    fi

    log "Applying labels across all repos..."
    if [ -f "$ORG_DIR/.github/scripts/apply-labels.sh" ]; then
        bash "$ORG_DIR/.github/scripts/apply-labels.sh" "$ORG" 2>/dev/null && ok "Labels applied" || warn "Some label operations failed"
    fi

    log "Creating good-first-issue tickets..."
    if [ -f "$ORG_DIR/.github/scripts/create-good-first-issues.sh" ]; then
        bash "$ORG_DIR/.github/scripts/create-good-first-issues.sh" 2>/dev/null && ok "Issues created" || warn "Some issue operations failed"
    fi

    log "Enabling GitHub Discussions..."
    gh repo edit "$ORG/streamline" --enable-discussions 2>/dev/null && ok "Discussions enabled" || warn "Could not enable discussions"

    ok "Phase 3 complete"
}

# ─── Phase 4: Testcontainers Submission ──────────────────────────────────────
phase4() {
    log "Phase 4: Testcontainers Submission"

    echo ""
    echo "  Submit Testcontainers modules to official catalog:"
    echo ""
    echo "  Java:   https://github.com/testcontainers/testcontainers-java/issues/new"
    echo "  Python: https://github.com/testcontainers/testcontainers-python/issues/new"
    echo "  Go:     https://github.com/testcontainers/testcontainers-go/issues/new"
    echo "  Node:   https://github.com/testcontainers/testcontainers-node/issues/new"
    echo "  .NET:   https://github.com/testcontainers/testcontainers-dotnet/issues/new"
    echo ""
    echo "  Template:"
    echo "  Title: [Module Request] Streamline — Kafka-compatible streaming platform"
    echo "  Body: Streamline is a Kafka-compatible, single-binary streaming platform."
    echo "        Docker image: ghcr.io/streamlinelabs/streamline:latest"
    echo "        Ports: 9092 (Kafka), 9094 (HTTP)"
    echo "        Health: GET http://localhost:9094/health"
    echo "        We maintain SDK-specific Testcontainers modules at:"
    echo "        https://github.com/streamlinelabs/streamline-{lang}-sdk/tree/main/testcontainers"
    echo ""
    ok "Phase 4 — manual submission links provided"
}

# ─── Main ────────────────────────────────────────────────────────────────────
main() {
    echo ""
    echo "  ⚡ Streamline Launch Automation"
    echo "  ────────────────────────────────"
    echo "  Mode: $([ "$DRY_RUN" = true ] && echo 'DRY RUN' || echo 'LIVE')"
    echo ""

    case "$PHASE" in
        1) phase1 ;;
        2)
            phase1
            echo ""
            phase2
            ;;
        3) phase3 ;;
        4) phase4 ;;
        all)
            phase1
            echo ""
            phase2
            echo ""
            phase3
            echo ""
            phase4
            echo ""
            log "🚀 All phases complete!"
            echo ""
            echo "  Next steps:"
            echo "  1. Post Show HN (draft in docs/LAUNCH_CHECKLIST.md)"
            echo "  2. Post on Reddit r/rust, r/programming, r/selfhosted"
            echo "  3. Post Twitter thread (draft in docs/LAUNCH_CHECKLIST.md)"
            echo "  4. Monitor metrics at github.com/$ORG/streamline"
            ;;
        *) echo "Invalid phase: $PHASE"; exit 1 ;;
    esac
}

main
