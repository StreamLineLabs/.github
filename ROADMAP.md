# Streamline Roadmap

> **Last updated:** 2026-02-20

## Vision

Streamline aims to be the **simplest, fastest way to add real-time streaming to any application** — a single binary under 50 MB, zero configuration, full Kafka protocol compatibility, and first-class support for every major language and deployment target. We are building the Redis of streaming: instant to start, trivial to operate, and powerful enough for production.

---

## Current Release — v0.2.0

*Released 2026-01-23*

| Area | Highlights |
|---|---|
| **Core Server** | Thread-per-core I/O routing, improved adaptive flush, sub-millisecond p99 tail latencies |
| **Analytics** | Graduated to **Stable** — built-in consumer-lag dashboards, throughput histograms, per-topic metrics |
| **Sinks** | Apache Iceberg and Delta Lake sink connectors (Experimental) |
| **SDKs** | All seven SDKs (Java, Python, Go, Node.js, Rust, .NET, WASM) updated to v0.2.0 with unified error codes and retry semantics |
| **Operator** | Kubernetes operator supports rolling upgrades and `StreamlineTopic` partitioning hints |
| **Terraform** | Provider v0.2.0 with full CRUD for topics, users, and ACLs |
| **Tooling** | VS Code extension syntax highlighting for StreamQL; Homebrew tap updated |

---

## Next Release — v0.3.0

*Targeting Q2 2026*

| Area | Planned Work |
|---|---|
| **Transactions** | Promote transaction support from Beta → **Stable**; exactly-once semantics across producer sessions |
| **Schema Registry** | Built-in schema registry (Avro, Protobuf, JSON Schema) — Beta → **Stable** |
| **Clustering** | Multi-node clustering with automatic partition rebalancing (Beta) |
| **Replication** | Synchronous and asynchronous replication modes (Beta) |
| **StreamQL** | Query language improvements — windowed aggregations, temporal joins (Experimental) |
| **CDC** | Change Data Capture connectors for PostgreSQL and MySQL (Experimental) |
| **SDKs** | Schema-aware serialization, transactional producer APIs across all SDKs |
| **Docs** | Interactive quick-start tutorials, SDK comparison guide, architecture deep-dive |
| **Cloud** | Streamline Cloud managed service — private beta |

---

## Future — v0.5.0+

*Strategic direction for late 2026 and beyond*

- **Edge Deployment** — Sub-10 MB builds targeting IoT gateways and edge nodes; WASM-based embedded runtime for browser and serverless environments.
- **Tiered Storage** — Transparent offload of cold segments to S3-compatible object stores while keeping hot data on local NVMe.
- **Multi-Tenancy** — Namespace isolation, per-tenant quotas, and fine-grained RBAC for shared clusters.
- **Sink Ecosystem Expansion** — Connectors for ClickHouse, DuckDB, Snowflake, and BigQuery; community connector SDK.
- **StreamQL GA** — Graduate StreamQL to Stable with a full SQL-like query surface, materialized views, and a REST query API.
- **Streamline Marketplace** — Curated WASM plugin marketplace for transforms, filters, and custom sinks.
- **Geo-Replication** — Cross-region replication with conflict-free merge semantics for global deployments.

---

## Feature Stability Guide

Every module in Streamline is assigned a stability tier. Tier definitions:

| Tier | Meaning |
|---|---|
| **Stable** | Production-ready. Covered by semantic versioning guarantees. Breaking changes only in major releases. |
| **Beta** | Feature-complete but may have API changes between minor releases. Safe for staging and early production. |
| **Experimental** | Under active development. APIs will change. Feedback welcome — not recommended for production. |

### Module Status

| Module | Tier | Notes |
|---|---|---|
| Server Core | **Stable** | Single-binary runtime, CLI, configuration |
| Storage Engine | **Stable** | Append-only log, segment management, compaction |
| Consumer Groups | **Stable** | Rebalancing, offset tracking, group coordination |
| Kafka Protocol | **Stable** | Wire-compatible with Kafka 0.11+ clients |
| Configuration | **Stable** | TOML config, environment variables, sensible defaults |
| Error Handling | **Stable** | Structured error codes, consistent across SDKs |
| Analytics | **Stable** | Metrics, dashboards, consumer-lag tracking |
| Embedded SDK | **Beta** | In-process Rust SDK for embedding Streamline |
| Transactions | **Beta** | Exactly-once producer sessions |
| Clustering | **Beta** | Multi-node coordination and partition assignment |
| Replication | **Beta** | Leader-follower replication |
| Schema Registry | **Beta** | Built-in schema management |
| Sink Connectors | **Experimental** | Iceberg, Delta Lake, and future connectors |
| StreamQL | **Experimental** | SQL-like query language for streaming data |
| CDC | **Experimental** | Change Data Capture source connectors |
| Edge Runtime | **Experimental** | Lightweight builds for constrained environments |

---

## Influencing the Roadmap

We build Streamline in the open and prioritize based on community feedback.

- **Feature requests** — Open a [GitHub Discussion](https://github.com/StreamlineLabs/streamline/discussions) or upvote an existing one.
- **Bug reports** — File an issue in the relevant repository using our [issue templates](https://github.com/StreamlineLabs/.github/tree/main/ISSUE_TEMPLATE).
- **Contributing** — Read our [Contributing Guide](./CONTRIBUTING.md) to get started. First-time contributors are welcome — look for issues labeled `good first issue`.
- **RFCs** — Major features go through an RFC process. Propose one by opening a pull request in the core repository under `docs/rfcs/`.

*This roadmap reflects current plans and is subject to change. Items may be reprioritized based on community feedback, technical constraints, and ecosystem developments.*
