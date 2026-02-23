# Awesome Streamline [![Awesome](https://awesome.re/badge.svg)](https://awesome.re)

> A curated list of awesome resources for [Streamline](https://github.com/streamlinelabs/streamline) — The Redis of Streaming.

Streamline is a Kafka-compatible, single-binary streaming platform. <50MB, zero config, 7 SDKs.

---

## Contents

- [Official Resources](#official-resources)
- [SDKs & Client Libraries](#sdks--client-libraries)
- [Infrastructure & Operations](#infrastructure--operations)
- [Developer Tools](#developer-tools)
- [Connectors & Integrations](#connectors--integrations)
- [Tutorials & Guides](#tutorials--guides)
- [Community](#community)
- [Comparisons & Benchmarks](#comparisons--benchmarks)

---

## Official Resources

- [Streamline Core Server](https://github.com/streamlinelabs/streamline) — The core streaming server (Rust)
- [Documentation](https://streamlinelabs.dev) — Official docs (Docusaurus)
- [API Stability Guide](https://github.com/streamlinelabs/streamline/blob/main/docs/API_STABILITY.md) — Module stability tiers, Kafka compatibility matrix
- [Roadmap](https://github.com/streamlinelabs/.github/blob/main/ROADMAP.md) — Public roadmap
- [Blog](https://streamlinelabs.dev/blog) — Official blog

## SDKs & Client Libraries

| Language | Repository | Package |
|----------|-----------|---------|
| Java | [streamline-java-sdk](https://github.com/streamlinelabs/streamline-java-sdk) | Maven Central |
| Python | [streamline-python-sdk](https://github.com/streamlinelabs/streamline-python-sdk) | PyPI |
| Go | [streamline-go-sdk](https://github.com/streamlinelabs/streamline-go-sdk) | pkg.go.dev |
| Node.js/TypeScript | [streamline-node-sdk](https://github.com/streamlinelabs/streamline-node-sdk) | npm |
| Rust | [streamline-rust-sdk](https://github.com/streamlinelabs/streamline-rust-sdk) | crates.io |
| .NET/C# | [streamline-dotnet-sdk](https://github.com/streamlinelabs/streamline-dotnet-sdk) | NuGet |
| WebAssembly | [streamline-wasm-sdk](https://github.com/streamlinelabs/streamline-wasm-sdk) | npm (@streamlinelabs/streamline-wasm) |

### Compatible Kafka Clients

Streamline is compatible with standard Kafka clients — no SDK required:

- [librdkafka](https://github.com/confluentinc/librdkafka) — C/C++ (and all wrappers: confluent-kafka-python, confluent-kafka-go, node-rdkafka)
- [kafka-python](https://github.com/dpkp/kafka-python) — Pure Python
- [aiokafka](https://github.com/aio-libs/aiokafka) — Async Python
- [Sarama](https://github.com/IBM/sarama) — Go
- [franz-go](https://github.com/twmb/franz-go) — Modern Go
- [KafkaJS](https://github.com/tulios/kafkajs) — Node.js
- [kafka-clients](https://kafka.apache.org/documentation/#api) — Official Java

## Infrastructure & Operations

- [streamline-operator](https://github.com/streamlinelabs/streamline-operator) — Kubernetes operator (CRDs: StreamlineCluster, StreamlineTopic, StreamlineUser)
- [terraform-provider-streamline](https://github.com/streamlinelabs/terraform-provider-streamline) — Terraform provider for IaC
- [streamline-deploy](https://github.com/streamlinelabs/streamline-deploy) — Helm charts, Docker Compose, K8s manifests
- [homebrew-tap](https://github.com/streamlinelabs/homebrew-tap) — `brew install streamline`

### Deployment Options

```bash
# Homebrew (macOS/Linux)
brew install streamlinelabs/tap/streamline

# Docker
docker run -p 9092:9092 -p 9094:9094 ghcr.io/streamlinelabs/streamline:latest

# Helm
helm install streamline streamlinelabs/streamline

# Binary (no dependencies!)
curl -fsSL https://get.streamline.dev | sh
./streamline
```

## Developer Tools

- [streamline-vscode](https://github.com/streamlinelabs/streamline-vscode) — VS Code extension (topic browser, message viewer, schema registry)
- [streamline-cli](https://github.com/streamlinelabs/streamline) — Built-in CLI with 12 command groups
- [Interactive Playground](https://streamlinelabs.dev/playground) — Browser-based playground (no install needed)
- [Benchmark Dashboard](https://streamlinelabs.dev/benchmarks) — Live performance comparison vs Kafka & Redpanda

## Connectors & Integrations

- [streamline-marketplace](https://github.com/streamlinelabs/streamline-marketplace) — WASM transform marketplace
- Built-in WASM transforms: json-filter, pii-redactor, field-router, schema-validator, timestamp-enricher, csv-to-json, deduplicator
- [Streamline Connect](https://github.com/streamlinelabs/streamline/tree/main/src/connect) — Native connector framework (Kafka Connect REST API compatible)

### Protocol Support

Streamline natively speaks multiple protocols on a single port:

| Protocol | Port | Use Case |
|----------|------|----------|
| Kafka wire protocol | 9092 | Standard Kafka clients |
| MQTT 3.1.1/5.0 | 1883 | IoT devices, sensors |
| AMQP 1.0 | 5672 | Enterprise messaging |
| gRPC | 9096 | Cloud-native services |
| HTTP/REST | 9094 | Health, metrics, admin |
| WebSocket | 9094 | Browser clients (WASM SDK) |

## Tutorials & Guides

- [5-Minute Quickstart](https://streamlinelabs.dev/docs/getting-started/quickstart)
- [Migrating from Kafka](https://streamlinelabs.dev/docs/operations/kafka-migration)
- [Kafka Client Compatibility](https://streamlinelabs.dev/docs/concepts/kafka-compatibility)
- [SDK Guides](https://streamlinelabs.dev/docs/sdks/) — Per-language quickstart guides
- [Cookbook](https://streamlinelabs.dev/docs/cookbook) — 12 patterns (CQRS, event sourcing, saga, etc.)
- [Architecture Decision Records](https://streamlinelabs.dev/docs/architecture/adrs/) — 27+ ADRs

## Community

- [Discord](https://discord.gg/streamlinelabs) — Real-time chat
- [GitHub Discussions](https://github.com/streamlinelabs/streamline/discussions) — Q&A, ideas, show & tell
- [Contributing Guide](https://github.com/streamlinelabs/.github/blob/main/CONTRIBUTING.md)
- [Code of Conduct](https://github.com/streamlinelabs/.github/blob/main/CODE_OF_CONDUCT.md)

## Comparisons & Benchmarks

| Feature | Streamline | Kafka | Redpanda |
|---------|-----------|-------|----------|
| Binary size | ~8 MB | ~300 MB* | ~150 MB |
| Startup time | ~45 ms | ~12 sec | ~2.5 sec |
| Memory (idle) | ~15 MB | ~500 MB | ~200 MB |
| Dependencies | None | JVM + ZK/KRaft | None |
| SDK languages | 7 + WASM | All (librdkafka) | 3 |
| Protocols | Kafka+MQTT+AMQP+gRPC | Kafka | Kafka+HTTP |
| Embedded mode | ✅ (library crate) | ❌ | ❌ |
| WASM transforms | ✅ (marketplace) | ❌ | ❌ |
| GitOps native | ✅ (plan/apply/watch) | ❌ | ❌ |

*Including JVM + ZooKeeper

---

## Contributing

Contributions welcome! Please read [CONTRIBUTING.md](https://github.com/streamlinelabs/.github/blob/main/CONTRIBUTING.md) first, then open a PR to add your resource.

## License

[Apache-2.0](LICENSE)
