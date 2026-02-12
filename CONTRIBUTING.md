# Contributing to StreamLine Labs

Thank you for your interest in contributing! This guide applies to all repositories under the [StreamLine Labs](https://github.com/streamlinelabs) organization.

## Getting Started

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Make your changes
4. Run tests and linting
5. Commit your changes (`git commit -m "Add my feature"`)
6. Push to your fork (`git push origin feature/my-feature`)
7. Open a Pull Request

## Development Guidelines

- Write clear commit messages
- Add tests for new functionality
- Update documentation if needed
- Follow the existing code style in each repository

## Language-Specific Guidelines

| Repository | Language | Build | Test |
|---|---|---|---|
| `streamline` | Rust | `cargo build` | `cargo test` |
| `streamline-operator` | Rust | `cargo build` | `cargo test` |
| `streamline-rust-sdk` | Rust | `cargo build` | `cargo test` |
| `terraform-provider-streamline` | Go | `go build ./...` | `go test ./...` |
| `streamline-go-sdk` | Go | `go build ./...` | `go test ./...` |
| `streamline-java-sdk` | Java | `mvn compile` | `mvn test` |
| `streamline-python-sdk` | Python | `pip install -e .` | `pytest` |
| `streamline-node-sdk` | TypeScript | `npm run build` | `npm test` |
| `streamline-dotnet-sdk` | C# | `dotnet build` | `dotnet test` |

## Development Time Estimates

| Task | Time | Command |
|------|------|---------|
| First build (Lite edition) | ~2-3 min | `cargo build` |
| First build (Full edition) | ~5-8 min | `cargo build --features full` |
| Quick validation | ~30 sec | `make quick-check` |
| Run Lite tests | ~1-2 min | `make test-lite` |
| Run full test suite | ~5-10 min | `make test` |
| Cross-SDK tests | ~3-5 min | `make test-cross-sdk` |

### When to Use Which Test Command

- **During development**: `make quick-check` (compile check only, ~30s)
- **Before committing**: `make test-lite` (fast unit tests, ~1-2 min)
- **Before opening PR**: `make validate` (full format + lint + test + docs)
- **Testing with all features**: `make test` (comprehensive, ~5-10 min)

## Reporting Issues

- Use the **Bug Report** or **Feature Request** issue templates
- Search existing issues before creating a new one
- Include reproduction steps for bugs

## Code of Conduct

All contributors are expected to follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## License

By contributing, you agree that your contributions will be licensed under the Apache-2.0 License.
