# ⚡ StreamlineLabs

**The Redis of Streaming** — A Kafka-compatible streaming platform that fits in a single binary.

> Zero config. Zero dependencies. Under 50MB. Full Kafka protocol support.

## Why Streamline?

| | Kafka | Streamline |
|---|---|---|
| **Setup** | ZooKeeper/KRaft + brokers + config | Single binary, zero config |
| **Binary Size** | 200MB+ JVM | 8MB (Lite) / 20MB (Full) |
| **Time to First Message** | Minutes–hours | Seconds |
| **Protocol** | Kafka wire protocol | ✅ Same — full compatibility |
| **SDKs** | Java-centric | 9 languages native |
| **Use Cases** | Production clusters | Dev → Prod, anywhere |

## 🧪 Help Test Streamline

Tester interest collection is open for upcoming release candidates. Executable
testing is currently blocked until signed artifacts, checksums, and immutable
images are published.

- Read the [Tester Program](https://github.com/streamlinelabs/.github/blob/main/TESTING/README.md)
- Review the current [release readiness manifest](https://github.com/streamlinelabs/.github/blob/main/TESTING/release-candidate.json)
- Submit the **Tester Interest** form from the
  [organization issue chooser](https://github.com/streamlinelabs/.github/issues/new/choose)

Do not install an unversioned `latest` build or begin test scenarios until the
manifest is marked `ready`.

## 📦 Ecosystem

### Core
| Repository | Description |
|---|---|
| [streamline](https://github.com/streamlinelabs/streamline) | Core server, CLI & embedded SDK (Rust) |
| [streamline-cloud](https://github.com/streamlinelabs/streamline-cloud) | Managed cloud platform |

### SDKs — Pick Your Language

| Language | Repository | Protocol | Status |
|---|---|---|---|
| ☕ Java | [streamline-java-sdk](https://github.com/streamlinelabs/streamline-java-sdk) | Kafka | ✅ Production |
| 🐍 Python | [streamline-python-sdk](https://github.com/streamlinelabs/streamline-python-sdk) | Kafka | ✅ Production |
| 🔵 Go | [streamline-go-sdk](https://github.com/streamlinelabs/streamline-go-sdk) | Kafka | ✅ Production |
| 🟢 Node.js | [streamline-node-sdk](https://github.com/streamlinelabs/streamline-node-sdk) | Kafka | ✅ Production |
| 🦀 Rust | [streamline-rust-sdk](https://github.com/streamlinelabs/streamline-rust-sdk) | Kafka | ✅ Production |
| 🟣 .NET | [streamline-dotnet-sdk](https://github.com/streamlinelabs/streamline-dotnet-sdk) | Kafka | ✅ Production |
| 🌐 WASM | [streamline-wasm-sdk](https://github.com/streamlinelabs/streamline-wasm-sdk) | WebSocket | ✅ Production |
| 🟠 Kotlin | [streamline-kotlin-sdk](https://github.com/streamlinelabs/streamline-kotlin-sdk) | WebSocket | 🧪 Alpha |
| 🍎 Swift | [streamline-swift-sdk](https://github.com/streamlinelabs/streamline-swift-sdk) | WebSocket | 🧪 Alpha |

### Infrastructure & Tooling
| Repository | Description |
|---|---|
| [streamline-operator](https://github.com/streamlinelabs/streamline-operator) | Kubernetes operator (CRDs for clusters, topics, users) |
| [terraform-provider-streamline](https://github.com/streamlinelabs/terraform-provider-streamline) | Terraform provider |
| [streamline-deploy](https://github.com/streamlinelabs/streamline-deploy) | Helm charts, K8s manifests & Docker |
| [homebrew-tap](https://github.com/streamlinelabs/homebrew-tap) | Homebrew formulae |
| [streamline-marketplace](https://github.com/streamlinelabs/streamline-marketplace) | WASM transform marketplace (25+ transforms) |

### Developer Tools
| Repository | Description |
|---|---|
| [streamline-vscode](https://github.com/streamlinelabs/streamline-vscode) | VS Code extension (topic browser, message viewer, StreamQL) |
| [streamline-desktop](https://github.com/streamlinelabs/streamline-desktop) | Desktop app (Tauri — macOS/Linux/Windows) |
| [streamline-docs](https://github.com/streamlinelabs/streamline-docs) | Documentation website |

## 🎯 Use Cases

- **Local Development** — Replace heavy Kafka setups with a single binary
- **CI/CD Testing** — Spin up in milliseconds for integration tests
- **Edge Streaming** — Deploy anywhere with minimal footprint
- **IoT & Mobile** — Browser (WASM) and mobile (Kotlin/Swift) SDKs
- **Kafka Migration** — Evaluate with zero risk — same protocol, same clients

## 💬 Community

- 💬 [GitHub Discussions](https://github.com/streamlinelabs/streamline/discussions) — Ask questions, share ideas
- 💭 [Discord](https://discord.gg/streamlinelabs) — Real-time chat with the community
- 🐛 [Issue Tracker](https://github.com/streamlinelabs/streamline/issues) — Bug reports and feature requests
- 📖 [Documentation](https://streamlinelabs.dev) — Guides, API reference, tutorials
- 🗺️ [Roadmap](https://github.com/streamlinelabs/.github/blob/main/ROADMAP.md) — What's coming next
- 🤝 [Contributing](https://github.com/streamlinelabs/.github/blob/main/CONTRIBUTING.md) — We welcome contributions!

## License

Apache-2.0
