#!/usr/bin/env bash
# Set GitHub topic tags for all StreamlineLabs repositories
# Usage: ./set-topic-tags.sh
# Requires: gh CLI authenticated with appropriate permissions

set -euo pipefail

ORG="streamlinelabs"

set_topics() {
    local repo="$1"
    shift
    echo "Setting topics for $ORG/$repo..."
    for topic in "$@"; do
        gh repo edit "$ORG/$repo" --add-topic "$topic" 2>/dev/null || true
    done
}

# Core server
set_topics "streamline" \
    streaming kafka kafka-alternative message-queue event-streaming rust single-binary developer-tools

# SDKs
set_topics "streamline-java-sdk" \
    streaming kafka java spring-boot sdk event-streaming
set_topics "streamline-python-sdk" \
    streaming kafka python asyncio sdk event-streaming
set_topics "streamline-go-sdk" \
    streaming kafka golang sdk event-streaming
set_topics "streamline-node-sdk" \
    streaming kafka typescript nodejs sdk event-streaming
set_topics "streamline-rust-sdk" \
    streaming kafka rust tokio sdk event-streaming
set_topics "streamline-dotnet-sdk" \
    streaming kafka dotnet csharp sdk event-streaming
set_topics "streamline-kotlin-sdk" \
    streaming kafka kotlin coroutines sdk event-streaming
set_topics "streamline-swift-sdk" \
    streaming kafka swift ios macos sdk event-streaming
set_topics "streamline-wasm-sdk" \
    streaming kafka webassembly wasm sdk browser

# Infrastructure
set_topics "streamline-operator" \
    kubernetes operator streaming kafka k8s crd
set_topics "terraform-provider-streamline" \
    terraform terraform-provider streaming kafka infrastructure-as-code
set_topics "streamline-deploy" \
    docker helm kubernetes deployment streaming kafka

# Tools & docs
set_topics "streamline-docs" \
    documentation docusaurus streaming kafka
set_topics "streamline-vscode" \
    vscode vscode-extension streaming kafka developer-tools

# Other
set_topics "streamline-marketplace" \
    marketplace webassembly wasm streaming transforms
set_topics "streamline-cloud" \
    cloud saas streaming kafka control-plane
set_topics "streamline-desktop" \
    desktop tauri streaming kafka cross-platform
set_topics "homebrew-tap" \
    homebrew homebrew-tap streaming kafka package-manager

echo ""
echo "✅ Topic tags set for all repos."
echo "Verify at: https://github.com/orgs/$ORG/repositories"
