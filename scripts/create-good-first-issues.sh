#!/usr/bin/env bash
# Create "good first issue" GitHub issues across StreamlineLabs repos.
# Prerequisites: gh CLI authenticated with appropriate permissions.
#
# Usage: ./create-good-first-issues.sh
# Dry run: DRY_RUN=1 ./create-good-first-issues.sh

set -euo pipefail

ORG="streamlinelabs"
DRY_RUN="${DRY_RUN:-0}"

create_issue() {
    local repo="$1"
    local title="$2"
    local body="$3"
    local labels="good first issue"

    if [ "$DRY_RUN" = "1" ]; then
        echo "[DRY RUN] $ORG/$repo: $title"
        return
    fi

    echo "Creating: $ORG/$repo — $title"
    gh issue create \
        --repo "$ORG/$repo" \
        --title "$title" \
        --body "$body" \
        --label "$labels" || echo "  ⚠️  Failed (label may need creating first)"
}

echo "=== StreamlineLabs Good First Issues ==="
echo ""

# --- Core Server ---

create_issue "streamline" \
    "docs: Add inline examples to public API documentation" \
    "## Description
Several public API functions in \`src/\` modules are missing doc examples (\`/// # Examples\` blocks).

## Task
- Pick 3-5 public functions that lack examples
- Add idiomatic \`/// # Examples\` blocks with \`rust,no_run\` code fences
- Run \`cargo doc --open\` to verify rendering

## Helpful Context
- See existing examples in \`src/config.rs\` for the pattern
- [Rust doc examples guide](https://doc.rust-lang.org/rustdoc/write-documentation/documentation-tests.html)"

create_issue "streamline" \
    "test: Add unit tests for config parsing edge cases" \
    "## Description
The configuration parser in \`src/config.rs\` could benefit from additional edge case tests.

## Task
- Add tests for: empty config file, invalid TOML, missing required fields, out-of-range numeric values
- Follow the existing test pattern in the file
- Run \`cargo test\` to verify

## Helpful Context
- Look at existing tests at the bottom of \`src/config.rs\`
- Use \`tempfile\` crate for temporary config files"

create_issue "streamline" \
    "docs: Improve error messages for common startup failures" \
    "## Description
When Streamline fails to start (port in use, bad config, missing permissions), the error messages could be more actionable.

## Task
- Find 2-3 common error paths in \`src/server.rs\` or \`src/config.rs\`
- Improve the error messages to include what went wrong AND what to do about it
- Example: \`Port 9092 already in use\` → \`Port 9092 already in use. Stop the existing process or set a different port with --port\`

## Helpful Context
- Search for \`StreamlineError\` usage patterns
- Keep messages concise but actionable"

create_issue "streamline" \
    "chore: Add shell completion scripts for fish shell" \
    "## Description
The CLI has shell completions for bash and zsh but not fish.

## Task
- Add fish shell completion generation using clap's built-in support
- Update the shell-completions documentation
- Test with \`streamline-cli completions fish\`

## Helpful Context
- See existing completions in \`src/cli.rs\`
- [clap completions guide](https://docs.rs/clap_complete/latest/clap_complete/)"

create_issue "streamline" \
    "ci: Add markdown link checker to CI" \
    "## Description
Documentation markdown files may contain broken links over time.

## Task
- Add a CI job using \`lychee\` or \`markdown-link-check\` to verify links in \`*.md\` files
- Configure to ignore external URLs that require auth
- Add to the existing \`ci.yml\` workflow

## Helpful Context
- [lychee link checker](https://github.com/lycheeverse/lychee)
- Only check \`docs/\`, \`README.md\`, \`CONTRIBUTING.md\`"

# --- SDKs ---

create_issue "streamline-python-sdk" \
    "docs: Add type annotations to all public API methods" \
    "## Description
Some public methods in \`streamline_sdk/\` are missing complete type annotations.

## Task
- Run \`mypy --strict\` and fix any missing annotations in public APIs
- Focus on return types and parameter types
- Don't change any logic, just add type hints

## Helpful Context
- The project already uses mypy — see \`pyproject.toml\`
- Follow existing patterns in the codebase"

create_issue "streamline-python-sdk" \
    "test: Add tests for connection error handling" \
    "## Description
Test coverage for connection failures (server unreachable, timeout, DNS resolution) could be improved.

## Task
- Add pytest tests that verify graceful error handling when the server is unavailable
- Test reconnection behavior
- Use mocking to simulate network failures

## Helpful Context
- See existing tests in \`tests/\`
- Use \`pytest-asyncio\` for async test patterns"

create_issue "streamline-node-sdk" \
    "docs: Add JSDoc examples to Producer and Consumer classes" \
    "## Description
The Producer and Consumer classes could benefit from inline JSDoc \`@example\` blocks.

## Task
- Add \`@example\` blocks to key methods: \`produce()\`, \`consume()\`, \`subscribe()\`, \`close()\`
- Examples should be practical and copy-pasteable
- Run \`npm run build\` to verify no TypeScript errors

## Helpful Context
- See existing JSDoc in \`src/\`
- Run \`npx typedoc\` to preview generated docs"

create_issue "streamline-node-sdk" \
    "chore: Add Node.js 22 to CI test matrix" \
    "## Description
Node.js 22 is now LTS. Ensure the SDK works correctly.

## Task
- Add Node 22 to the CI matrix in \`.github/workflows/ci.yml\`
- Fix any test failures specific to Node 22
- Update README badge if needed

## Helpful Context
- Current matrix: Node 18, 20, 22 (verify if 22 is already there)"

create_issue "streamline-go-sdk" \
    "test: Add benchmark tests for producer throughput" \
    "## Description
The Go SDK would benefit from benchmark tests measuring producer throughput.

## Task
- Add \`Benchmark*\` functions in a \`_test.go\` file
- Measure: messages/sec for different batch sizes, message sizes
- Follow Go benchmark conventions (\`b.N\` loop, \`b.ReportMetric\`)

## Helpful Context
- See existing test files for patterns
- [Go benchmark guide](https://pkg.go.dev/testing#hdr-Benchmarks)"

create_issue "streamline-java-sdk" \
    "docs: Add Javadoc to all public classes and methods" \
    "## Description
Several public API classes are missing Javadoc documentation.

## Task
- Add Javadoc to all public classes and methods in \`streamline-client/src/main/java/\`
- Include \`@param\`, \`@return\`, and \`@throws\` tags
- Run \`mvn javadoc:javadoc\` to verify

## Helpful Context
- Focus on the main client, producer, and consumer classes"

create_issue "streamline-rust-sdk" \
    "test: Add integration test for consumer group rebalancing" \
    "## Description
Test that consumer group rebalancing works correctly when consumers join/leave.

## Task
- Add an integration test that starts 2 consumers in a group
- Verify partition assignment changes when one consumer disconnects
- Use the testcontainers setup for a real Streamline server

## Helpful Context
- See existing integration tests in \`tests/\`
- Use \`tokio::test\` with the testcontainers setup"

create_issue "streamline-dotnet-sdk" \
    "docs: Add XML documentation comments to public API" \
    "## Description
Public API classes need XML doc comments for IntelliSense support.

## Task
- Add \`<summary>\`, \`<param>\`, \`<returns>\`, and \`<example>\` XML doc comments
- Focus on \`StreamlineClient\`, \`StreamlineProducer\`, \`StreamlineConsumer\`
- Enable \`<GenerateDocumentationFile>true</GenerateDocumentationFile>\` in .csproj

## Helpful Context
- [C# XML docs guide](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/xmldoc/)"

# --- Infrastructure ---

create_issue "streamline-deploy" \
    "docs: Add resource sizing guide for Docker Compose" \
    "## Description
Users need guidance on Docker resource allocation for different workload sizes.

## Task
- Add a section to README.md with recommended CPU/memory for: dev (single user), small (< 10K msgs/sec), medium (< 100K msgs/sec)
- Include example \`docker-compose.override.yml\` with resource limits

## Helpful Context
- See existing README.md for format conventions"

create_issue "streamline-operator" \
    "docs: Add example manifests for common deployment patterns" \
    "## Description
Add ready-to-use example YAML files for common deployment scenarios.

## Task
- Create \`examples/\` directory with:
  - \`minimal-cluster.yaml\` (1 replica, no TLS)
  - \`production-cluster.yaml\` (3 replicas, TLS, anti-affinity)
  - \`topic-with-retention.yaml\`
  - \`user-with-acls.yaml\`
- Add links to these examples from the README

## Helpful Context
- See the CRD definitions in \`src/crd/\` for available fields"

create_issue "streamline-docs" \
    "docs: Fix broken internal links in documentation" \
    "## Description
Some internal links between documentation pages may be broken or point to wrong anchors.

## Task
- Run \`npm run build\` and check for broken link warnings
- Fix any reported broken links
- Verify with \`npm start\` and clicking through pages

## Helpful Context
- Docusaurus reports broken links during build
- Focus on the \`getting-started/\` and \`sdks/\` sections"

create_issue "streamline-vscode" \
    "feat: Add status bar item showing connection status" \
    "## Description
Add a VS Code status bar item that shows whether the extension is connected to a Streamline server.

## Task
- Create a status bar item (bottom bar) showing: 🟢 Connected / 🔴 Disconnected / 🟡 Connecting
- Update it when connection state changes
- Click should open the connection settings

## Helpful Context
- See [VS Code Status Bar API](https://code.visualstudio.com/api/extension-guides/status-bar)
- Look at existing extension activation in \`src/extension.ts\`"

echo ""
echo "=== Phase 2: Connector & Conformance Issues ==="
echo ""

# ─── Connector Implementation Issues ───
echo "🔌 Creating connector implementation issues..."

create_issue "streamline" \
    "[connector] Implement Elasticsearch sink" \
    "## Implement Elasticsearch Sink Connector

The connector catalog in \`src/connect/hub.rs\` defines an \`elasticsearch-sink\` connector.
Implement the actual I/O logic using the native connector trait in \`src/connect/native.rs\`.

**Config keys:** hosts, index, username, password, batch_size
**Reference:** \`src/connect/hub.rs\` → ConnectorEntry for elasticsearch-sink

## Getting Started
1. Read the existing \`ConsoleSinkConnector\` in \`src/connect/native.rs\` for the pattern
2. Implement \`SinkConnector\` trait with HTTP bulk index API calls
3. Add unit tests

Run: \`cargo test\`"

create_issue "streamline" \
    "[connector] Implement Redis sink (XADD/SET/PUBLISH)" \
    "## Implement Redis Sink Connector

Implement the \`redis-sink\` connector from the hub catalog.
Support three Redis operations: XADD (Streams), SET, and PUBLISH.

**Config keys:** url, command, key_field, stream_name
**Pattern:** Follow \`SinkConnector\` trait in \`src/connect/native.rs\`

Run: \`cargo test\`"

create_issue "streamline" \
    "[connector] Implement HTTP webhook sink" \
    "## Implement HTTP Webhook Sink

Forward messages to an HTTP endpoint via POST with configurable batching and retry.

**Config keys:** url, method, headers, batch_size, retry_count
**Pattern:** Follow \`SinkConnector\` trait

Run: \`cargo test\`"

create_issue "streamline" \
    "[connector] Implement Slack notification sink" \
    "## Implement Slack Sink Connector

Send messages to Slack channels via incoming webhook URL.
Support message templates and channel override.

**Config keys:** webhook_url, channel, username, template

Run: \`cargo test\`"

create_issue "streamline" \
    "[connector] Implement file source (tail mode)" \
    "## Implement File Source Connector

Read lines from files in tail mode (like \`tail -f\`).
Use tokio::fs with inotify (Linux) or kqueue (macOS) for file watching.

**Config keys:** path, mode (full/tail), delimiter

Run: \`cargo test\`"

# ─── SDK Conformance Issues ───
echo "🧪 Creating conformance test issues..."

create_issue "streamline-java-sdk" \
    "[conformance] Implement C01-C05 connection tests" \
    "## SDK Conformance: Connection & Discovery Tests

Implement tests C01-C05 from \`streamline/tests/cross_sdk/CONFORMANCE_SPEC.md\`:
- C01: connect_basic
- C02: connect_metadata
- C03: connect_api_versions
- C04: connect_invalid_addr
- C05: connect_close

Use the existing Testcontainers module for container lifecycle.

Run: \`mvn test\`"

create_issue "streamline-python-sdk" \
    "[conformance] Implement P01-P08 producer tests" \
    "## SDK Conformance: Producer Tests

Implement tests P01-P08 from \`streamline/tests/cross_sdk/CONFORMANCE_SPEC.md\`:
- P01: produce_single, P02: produce_keyed, P03: produce_batch
- P04: produce_null_key, P05: produce_large_value
- P06: produce_headers, P07: produce_multi_partition, P08: produce_json_value

Run: \`pytest tests/\`"

create_issue "streamline-go-sdk" \
    "[conformance] Implement G01-G08 consumer group tests" \
    "## SDK Conformance: Consumer Group Tests

Implement tests G01-G08 from \`streamline/tests/cross_sdk/CONFORMANCE_SPEC.md\`:
- G01: group_join, G02: group_commit_offset, G03: group_fetch_offset
- G04: group_auto_commit, G05: group_rebalance, G06: group_leave
- G07: group_independent, G08: group_describe

Run: \`go test ./...\`"

create_issue "streamline-node-sdk" \
    "[conformance] Implement N01-N10 consumer tests" \
    "## SDK Conformance: Consumer Tests

Implement tests N01-N10 from \`streamline/tests/cross_sdk/CONFORMANCE_SPEC.md\`:
Consumer tests covering ordering, headers, large messages, multi-partition, and offset seeking.

Run: \`npm test\`"

create_issue "streamline-dotnet-sdk" \
    "[conformance] Implement E01-E05 error handling tests" \
    "## SDK Conformance: Error Handling Tests

Implement tests E01-E05 from \`streamline/tests/cross_sdk/CONFORMANCE_SPEC.md\`:
- E01: error_unknown_topic, E02: error_invalid_partition
- E03: error_invalid_offset, E04: error_is_retryable, E05: error_has_hint

Run: \`dotnet test\`"

echo ""
echo "=== Done! ==="
echo "Total issues created across the organization."
echo ""
echo "Note: If 'good first issue' label doesn't exist in a repo, create it first:"
echo "  gh label create 'good first issue' --description 'Good for newcomers' --color 7057ff --repo \$ORG/\$REPO"
