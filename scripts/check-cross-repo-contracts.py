#!/usr/bin/env python3
"""Verify frozen route/request contracts shared by organization repositories.

The CRD checks here are a fast structural preflight. The organization workflow
then executes streamline-operator's Rust fixture validator, whose real
``ClusterSpec`` and ``TopicController`` acceptance functions are authoritative.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
CLOUD_OPERATOR_FIXTURE = (
    "streamline-cloud/control-plane/tests/fixtures/operator-contract-crs.json"
)
OPERATOR_CLUSTER_CRD = "streamline-operator/deploy/crds/streamlinecluster-crd.yaml"
OPERATOR_TOPIC_CRD = "streamline-operator/deploy/crds/streamlinetopic-crd.yaml"
CLOUD_PROVISIONER = "streamline-cloud/control-plane/src/provisioner.rs"
OPERATOR_CLOUD_OVERLAY = "streamline-operator/overlays/cloud/kustomization.yaml"
OPERATOR_CONTROL_PLANE_NAMESPACE = (
    "streamline-operator/overlays/cloud/control-plane-namespace.yaml"
)
ORG_CONTRACTS_WORKFLOW = ".github/.github/workflows/org-contracts.yml"

CHECKS: dict[str, tuple[str, ...]] = {
    "streamline/src/server/api.rs": (
        r'\.route\("/api/v1/topics",',
        r'\.route\("/api/v1/topics/:topic/messages",',
        r'"/api/v1/topics/:topic/partitions/:partition/messages",',
    ),
    "streamline/src/server/http.rs": (
        r'\.route\("/health",',
        r'\.route\("/health/ready",',
        r'\.route\("/info",',
    ),
    "streamline-desktop/src-tauri/src/topic_api.rs": (
        r'format!\("\{\}/api/v1/topics", self\.base_url\)',
        r'"\{\}/\{\}/partitions/\{partition\}/messages\?offset=0&limit=\{limit\}"',
    ),
    "streamline-desktop/src-tauri/src/main.rs": (
        r'format!\("\{\}/health/ready", http_base_url\(config\)\)',
        r'format!\("\{\}/info", http_base_url\(&config\)\)',
    ),
    "streamline-docs/src/pages/streamql.tsx": (
        r"fetch\(`\$\{serverUrl\}/api/v1/query`,",
        r"JSON\.stringify\(\{ sql: query\.trim\(\) \}\)",
    ),
    "homebrew-tap/streamline.rb": (
        r"Kernel\.system\([\s\S]*?http://127\.0\.0\.1:#\{http_port\}/health",
        r'shell_output\("curl -fsS http://127\.0\.0\.1:#\{http_port\}/info"\)',
        r'shell_output\("curl -fsS http://127\.0\.0\.1:#\{http_port\}/api/v1/topics"\)',
    ),
    "homebrew-tap/scripts/update-formula.sh": (
        r'MANIFEST_NAME="checksums\.txt"',
        r'SIGNATURE_NAME="checksums\.txt\.sig"',
        r'CERTIFICATE_NAME="checksums\.txt\.pem"',
        r'tarball="streamline-v\$\{VERSION\}-\$\{target\}\.tar\.gz"',
        r'COSIGN_IDENTITY="https://github\.com/StreamlineLabs/streamline/'
        r'\.github/workflows/release\.yml@refs/tags/v\$\{VERSION\}"',
        r'--certificate-identity "\$\{COSIGN_IDENTITY\}"',
        r'--certificate-oidc-issuer "\$\{COSIGN_OIDC_ISSUER\}"',
    ),
    "streamline/.github/workflows/release.yml": (
        r"streamline-\$\{\{ github\.ref_name \}\}-\$\{\{ matrix\.target \}\}\.tar\.gz",
        r"> checksums\.txt",
        r"--output-signature artifacts/checksums\.txt\.sig",
        r"--output-certificate artifacts/checksums\.txt\.pem",
    ),
    "streamline-cloud/control-plane/src/main.rs": (
        r'\.route\("/v1/clusters",',
        r'\.route\("/v1/usage",',
        r'"multi_broker_not_implemented"',
        r'"unsupported_replication_factor"',
        r'"user_management_not_implemented"',
    ),
    "streamline-cloud/dashboard/src/App.tsx": (
        r"\$\{API_BASE\}/v1/clusters",
        r"\$\{API_BASE\}/v1/usage",
    ),
    "streamline-operator/src/controllers/cluster.rs": (
        r'config\.push_str\("\[server\]\\n"\)',
        r'name: "STREAMLINE_CONFIG"\.to_string\(\)',
        r'path: Some\("/health/ready"\.to_string\(\)\)',
    ),
    "streamline-operator/src/bin/validate-cloud-fixture.rs": (
        r"serde_json::from_str\(contents\)",
        r"cluster\.spec\.validate\(\)",
        r"TopicController::unsupported_fields\(&topic\.spec\)",
    ),
    "streamline-operator/src/controllers/user.rs": (
        r'const UNSUPPORTED_REASON: &str = "UnsupportedByServer"',
        r"phase: UserPhase::Unsupported",
    ),
    "streamline-deploy/helm/streamline/templates/configmap.yaml": (
        r"STREAMLINE_TLS_CERT:",
        r"STREAMLINE_TLS_KEY:",
        r"STREAMLINE_AUTH_SASL_MECHANISMS:",
        r"STREAMLINE_AUTH_USERS_FILE:",
    ),
    ".github/workflow-templates/cross-repo-integration.yml": (
        r"repository: streamlinelabs/streamline-deploy[\s\S]*?path: deploy",
        r"repository: streamlinelabs/streamline[\s\S]*?path: core",
        r"context: core",
        r"file: deploy/Dockerfile",
        r"STREAMLINE_CORE_REF=\$\{\{ steps\.core\.outputs\.sha \}\}",
        # The Go live-server suite is behind a build tag and is selected by the
        # env var names the SDK actually reads; see the streamline-go-sdk
        # entries below, which freeze the other side of this contract.
        r"go test -json[\s\S]*?-tags=integration",
        r"STREAMLINE_BOOTSTRAP: localhost:9092",
        r"STREAMLINE_HTTP: http://localhost:9094",
        r"STREAMLINE_REQUIRE_INTEGRATION: 'true'",
        r"GO_TEST_GUARD_PY",
    ),
    ".github/workflow-templates/sdk-conformance.yml": (
        r"go test -json[\s\S]*?-tags=integration",
        r"STREAMLINE_BOOTSTRAP: localhost:9092",
        r"STREAMLINE_HTTP: http://localhost:9094",
        r"STREAMLINE_REQUIRE_INTEGRATION: 'true'",
        r"GO_TEST_GUARD_PY",
    ),
    ".github/.github/workflows/org-contracts.yml": (
        r"dtolnay/rust-toolchain@stable",
        r"workspace/streamline/Cargo\.toml",
        r'workspace/\.github/scripts/sync-version\.sh "\$expected" --dry-run',
        r'workspace/\.github/scripts/check-version-lockstep\.sh --expect "\$expected"',
        r"cargo run --locked[\s\S]*?--manifest-path workspace/streamline-operator/Cargo\.toml"
        r"[\s\S]*?--bin validate-cloud-fixture[\s\S]*?"
        r"workspace/streamline-cloud/control-plane/tests/fixtures/"
        r"operator-contract-crs\.json",
    ),
    # The org templates depend on these exact names. If the SDK renames a build
    # tag or an environment variable, the templates silently stop exercising
    # the server — so the SDK side of the contract is frozen here too.
    "streamline-go-sdk/conformance_test.go": (
        r"(?m)^//go:build integration",
        r"(?m)^func TestP01_",
    ),
    "streamline-go-sdk/testutil_test.go": (
        r'EnvBootstrap\s*=\s*"STREAMLINE_BOOTSTRAP"',
        r'EnvHTTP\s*=\s*"STREAMLINE_HTTP"',
        r'EnvRequireIntegration\s*=\s*"STREAMLINE_REQUIRE_INTEGRATION"',
    ),
}

# Workflow templates whose `go test -run` filter must match a real test in the
# Go SDK's conformance suite.
GO_RUN_FILTER_SOURCES = (
    ".github/workflow-templates/cross-repo-integration.yml",
    ".github/workflow-templates/sdk-conformance.yml",
)
GO_CONFORMANCE_SUITE = "streamline-go-sdk/conformance_test.go"
# A whole `go test` command, including backslash line continuations, so a
# `-run` filter split across lines is still found.
GO_TEST_COMMAND = re.compile(r"(?m)^[^\S\n]*go\s+test\b(?:[^\n]*\\\n)*[^\n]*")
GO_RUN_FILTER = re.compile(r"-run\s+'([^']+)'")
GO_TEST_FUNCTION = re.compile(r"(?m)^func (Test[A-Za-z0-9_]+)\(")

RUBY_YAML_TO_JSON = (
    "document = YAML.safe_load(File.read(ARGV.fetch(0)), "
    "permitted_classes: [], permitted_symbols: [], aliases: false); "
    "STDOUT.write(JSON.generate(document))"
)


def read_json(path: Path, label: str, failures: list[str]) -> object | None:
    """Read a required JSON document without letting one error abort all checks."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        failures.append(f"{label}: could not read file: {error}")
    except json.JSONDecodeError as error:
        failures.append(f"{label}: invalid JSON: {error}")
    return None


def read_yaml(path: Path, label: str, failures: list[str]) -> object | None:
    """Parse trusted checked-in YAML with Ruby's standard safe loader.

    The organization checker intentionally has no Python package bootstrap.
    GitHub's Ubuntu runner and the supported local development environment both
    ship Ruby/Psych, so this keeps the contract hermetic without a floating
    ``pip install``. Missing Ruby is a hard failure, never a skipped schema
    check.
    """
    ruby = shutil.which("ruby")
    if ruby is None:
        failures.append(f"{label}: ruby is required to parse the operator CRD")
        return None
    result = subprocess.run(
        [ruby, "-rjson", "-ryaml", "-e", RUBY_YAML_TO_JSON, str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        failures.append(f"{label}: invalid or unsafe YAML: {detail}")
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        failures.append(f"{label}: YAML converter returned invalid JSON: {error}")
        return None


def rust_string_constant(
    source: str,
    name: str,
    relative_path: str,
    failures: list[str],
) -> str | None:
    """Read a public string constant used as a cross-repository contract."""
    match = re.search(
        rf'pub const {re.escape(name)}: &str = "([^"]+)";',
        source,
    )
    if match is None:
        failures.append(f"{relative_path}: missing public string constant {name}")
        return None
    return match.group(1)


def check_control_plane_namespace_access(failures: list[str]) -> int:
    """Match the operator namespace label to Cloud's HTTP 9094 selector."""
    provisioner_path = WORKSPACE / CLOUD_PROVISIONER
    overlay_path = WORKSPACE / OPERATOR_CLOUD_OVERLAY
    namespace_path = WORKSPACE / OPERATOR_CONTROL_PLANE_NAMESPACE

    try:
        provisioner = provisioner_path.read_text(encoding="utf-8")
    except OSError as error:
        failures.append(f"{CLOUD_PROVISIONER}: could not read file: {error}")
        return 0
    try:
        overlay = overlay_path.read_text(encoding="utf-8")
    except OSError as error:
        failures.append(f"{OPERATOR_CLOUD_OVERLAY}: could not read file: {error}")
        return 0

    label = rust_string_constant(
        provisioner,
        "CONTROL_PLANE_NAMESPACE_LABEL",
        CLOUD_PROVISIONER,
        failures,
    )
    value = rust_string_constant(
        provisioner,
        "CONTROL_PLANE_NAMESPACE_LABEL_VALUE",
        CLOUD_PROVISIONER,
        failures,
    )
    selector = re.compile(
        r'"namespaceSelector"\s*:\s*\{\s*"matchLabels"\s*:\s*\{\s*'
        r"\(CONTROL_PLANE_NAMESPACE_LABEL\)\s*:\s*"
        r"CONTROL_PLANE_NAMESPACE_LABEL_VALUE\s*\}\s*\}"
        r"[\s\S]{0,300}?\"port\"\s*:\s*9094"
    )
    if selector.search(provisioner) is None:
        failures.append(
            f"{CLOUD_PROVISIONER}: HTTP 9094 must use the declared control-plane "
            "namespace label and value constants"
        )

    if not re.search(
        r"(?m)^\s*-\s+path:\s+control-plane-namespace\.yaml\s*$",
        overlay,
    ):
        failures.append(
            f"{OPERATOR_CLOUD_OVERLAY}: must apply control-plane-namespace.yaml"
        )

    namespace = read_yaml(
        namespace_path,
        OPERATOR_CONTROL_PLANE_NAMESPACE,
        failures,
    )
    if not isinstance(namespace, dict):
        return 0
    if namespace.get("kind") != "Namespace":
        failures.append(f"{OPERATOR_CONTROL_PLANE_NAMESPACE}: kind must be Namespace")
    metadata = namespace.get("metadata")
    if not isinstance(metadata, dict):
        failures.append(
            f"{OPERATOR_CONTROL_PLANE_NAMESPACE}: metadata must be an object"
        )
        return 0
    if metadata.get("name") != "streamline-system":
        failures.append(
            f"{OPERATOR_CONTROL_PLANE_NAMESPACE}: must patch streamline-system"
        )
    labels = metadata.get("labels")
    if not isinstance(labels, dict):
        failures.append(
            f"{OPERATOR_CONTROL_PLANE_NAMESPACE}: metadata.labels must be an object"
        )
        return 0
    if label is not None and value is not None and labels.get(label) != value:
        failures.append(
            f"{OPERATOR_CONTROL_PLANE_NAMESPACE}: label {label!r} must equal "
            f"{value!r}, got {labels.get(label)!r}"
        )
    return 1


def value_matches_type(value: object, expected: str) -> bool:
    """Implement the OpenAPI primitive types used by the operator CRD."""
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    return False


def validate_openapi(
    value: object,
    schema: object,
    path: str,
    failures: list[str],
) -> None:
    """Validate the structural OpenAPI subset used by generated CRD schemas.

    Unknown fields are rejected deliberately. Kubernetes prunes an unknown CRD
    field by default; accepting one here would let Cloud request a setting that
    vanishes before the operator sees it.
    """
    if not isinstance(schema, dict):
        failures.append(f"{path}: operator schema node is not an object")
        return
    if value is None:
        if schema.get("nullable") is True:
            return
        failures.append(f"{path}: null is not allowed by the operator schema")
        return

    expected = schema.get("type")
    if expected is None and "properties" in schema:
        expected = "object"
    if not isinstance(expected, str):
        failures.append(f"{path}: operator schema has no supported type")
        return
    if not value_matches_type(value, expected):
        failures.append(f"{path}: expected {expected}, got {type(value).__name__}")
        return

    enum = schema.get("enum")
    if isinstance(enum, list) and value not in enum:
        failures.append(f"{path}: {value!r} is not one of {enum!r}")

    if expected == "object":
        assert isinstance(value, dict)
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            failures.append(f"{path}: operator object schema has invalid properties")
            return
        required = schema.get("required", [])
        if not isinstance(required, list):
            failures.append(f"{path}: operator object schema has invalid required list")
            return
        for name in required:
            if isinstance(name, str) and name not in value:
                failures.append(f"{path}.{name}: required field is missing")

        additional = schema.get("additionalProperties", False)
        for name, child in value.items():
            child_path = f"{path}.{name}"
            if name in properties:
                validate_openapi(child, properties[name], child_path, failures)
            elif additional is True:
                continue
            elif isinstance(additional, dict):
                validate_openapi(child, additional, child_path, failures)
            else:
                failures.append(
                    f"{child_path}: unknown field would be pruned by the operator CRD"
                )

    if expected == "array":
        assert isinstance(value, list)
        items = schema.get("items")
        if items is None:
            failures.append(f"{path}: operator array schema has no items definition")
            return
        for index, child in enumerate(value):
            validate_openapi(child, items, f"{path}[{index}]", failures)


def crd_contract(
    crd: object,
    relative_path: str,
    failures: list[str],
) -> tuple[str, str, dict[str, object]] | None:
    """Return ``(apiVersion, kind, spec schema)`` from the served CRD version."""
    if not isinstance(crd, dict):
        failures.append(f"{relative_path}: CRD must be an object")
        return None
    try:
        crd_spec = crd["spec"]
        group = crd_spec["group"]
        kind = crd_spec["names"]["kind"]
        versions = crd_spec["versions"]
    except (KeyError, TypeError):
        failures.append(f"{relative_path}: missing group, kind, or versions")
        return None
    if (
        not isinstance(group, str)
        or not isinstance(kind, str)
        or not isinstance(versions, list)
    ):
        failures.append(f"{relative_path}: malformed group, kind, or versions")
        return None

    served = [
        version
        for version in versions
        if isinstance(version, dict) and version.get("served") is True
    ]
    if len(served) != 1:
        failures.append(
            f"{relative_path}: expected exactly one served version, found {len(served)}"
        )
        return None
    version = served[0]
    try:
        name = version["name"]
        root_schema = version["schema"]["openAPIV3Schema"]
        spec_schema = root_schema["properties"]["spec"]
    except (KeyError, TypeError):
        failures.append(f"{relative_path}: served version has no spec OpenAPI schema")
        return None
    if not isinstance(name, str) or not isinstance(spec_schema, dict):
        failures.append(f"{relative_path}: malformed served schema")
        return None
    return f"{group}/{name}", kind, spec_schema


def validate_cluster_fixture(
    fixture: object,
    crd: object,
    failures: list[str],
) -> int:
    """Structurally validate every generated StreamlineCluster against its CRD."""
    contract = crd_contract(crd, OPERATOR_CLUSTER_CRD, failures)
    if contract is None:
        return 0
    api_version, kind, spec_schema = contract

    if not isinstance(fixture, dict):
        failures.append(f"{CLOUD_OPERATOR_FIXTURE}: fixture must be an object")
        return 0
    namespace = fixture.get("namespace")
    if not isinstance(namespace, str) or not namespace.strip():
        failures.append(f"{CLOUD_OPERATOR_FIXTURE}: namespace must be non-empty")

    clusters = fixture.get("streamlineClusters")
    if not isinstance(clusters, dict) or not clusters:
        failures.append(
            f"{CLOUD_OPERATOR_FIXTURE}: streamlineClusters must be a non-empty object"
        )
        return 0

    checked = 0
    for plan, document in sorted(clusters.items()):
        label = f"{CLOUD_OPERATOR_FIXTURE}:streamlineClusters.{plan}"
        if not isinstance(plan, str) or not isinstance(document, dict):
            failures.append(f"{label}: cluster document must be an object")
            continue
        if document.get("apiVersion") != api_version:
            failures.append(
                f"{label}.apiVersion: expected {api_version!r}, "
                f"got {document.get('apiVersion')!r}"
            )
        if document.get("kind") != kind:
            failures.append(
                f"{label}.kind: expected {kind!r}, got {document.get('kind')!r}"
            )
        metadata = document.get("metadata")
        if not isinstance(metadata, dict):
            failures.append(f"{label}.metadata: must be an object")
        else:
            name = metadata.get("name")
            if not isinstance(name, str) or not name.strip():
                failures.append(f"{label}.metadata.name: must be non-empty")
            for field in ("labels", "annotations"):
                values = metadata.get(field, {})
                if not isinstance(values, dict) or not all(
                    isinstance(key, str) and isinstance(value, str)
                    for key, value in values.items()
                ):
                    failures.append(
                        f"{label}.metadata.{field}: must map strings to strings"
                    )

        spec = document.get("spec")
        validate_openapi(spec, spec_schema, f"{label}.spec", failures)
        checked += 1
    return checked


def validate_topic_fixture(
    fixture: object,
    crd: object,
    failures: list[str],
) -> int:
    """Structurally validate every generated StreamlineTopic against its CRD."""
    contract = crd_contract(crd, OPERATOR_TOPIC_CRD, failures)
    if contract is None:
        return 0
    api_version, kind, spec_schema = contract

    if not isinstance(fixture, dict):
        failures.append(f"{CLOUD_OPERATOR_FIXTURE}: fixture must be an object")
        return 0
    namespace = fixture.get("namespace")
    if not isinstance(namespace, str) or not namespace.strip():
        failures.append(f"{CLOUD_OPERATOR_FIXTURE}: namespace must be non-empty")
        namespace = None

    topics = fixture.get("streamlineTopics")
    if not isinstance(topics, dict) or not topics:
        failures.append(
            f"{CLOUD_OPERATOR_FIXTURE}: streamlineTopics must be a non-empty object"
        )
        return 0

    checked = 0
    for plan, document in sorted(topics.items()):
        label = f"{CLOUD_OPERATOR_FIXTURE}:streamlineTopics.{plan}"
        if not isinstance(plan, str) or not isinstance(document, dict):
            failures.append(f"{label}: topic document must be an object")
            continue
        if document.get("apiVersion") != api_version:
            failures.append(
                f"{label}.apiVersion: expected {api_version!r}, "
                f"got {document.get('apiVersion')!r}"
            )
        if document.get("kind") != kind:
            failures.append(
                f"{label}.kind: expected {kind!r}, got {document.get('kind')!r}"
            )

        metadata = document.get("metadata")
        if not isinstance(metadata, dict):
            failures.append(f"{label}.metadata: must be an object")
        else:
            name = metadata.get("name")
            if not isinstance(name, str) or not name.strip():
                failures.append(f"{label}.metadata.name: must be non-empty")
            if namespace is not None and metadata.get("namespace") != namespace:
                failures.append(
                    f"{label}.metadata.namespace: expected fixture namespace "
                    f"{namespace!r}, got {metadata.get('namespace')!r}"
                )
            labels = metadata.get("labels", {})
            if not isinstance(labels, dict) or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in labels.items()
            ):
                failures.append(f"{label}.metadata.labels: must map strings to strings")

        spec = document.get("spec")
        validate_openapi(spec, spec_schema, f"{label}.spec", failures)
        checked += 1
    return checked


def check_cloud_operator_fixture(failures: list[str]) -> tuple[int, int]:
    fixture_path = WORKSPACE / CLOUD_OPERATOR_FIXTURE
    cluster_crd_path = WORKSPACE / OPERATOR_CLUSTER_CRD
    topic_crd_path = WORKSPACE / OPERATOR_TOPIC_CRD
    fixture = read_json(fixture_path, CLOUD_OPERATOR_FIXTURE, failures)
    cluster_crd = read_yaml(cluster_crd_path, OPERATOR_CLUSTER_CRD, failures)
    topic_crd = read_yaml(topic_crd_path, OPERATOR_TOPIC_CRD, failures)
    if fixture is None:
        return 0, 0
    clusters = (
        validate_cluster_fixture(fixture, cluster_crd, failures)
        if cluster_crd is not None
        else 0
    )
    topics = (
        validate_topic_fixture(fixture, topic_crd, failures)
        if topic_crd is not None
        else 0
    )
    return clusters, topics


def self_test() -> int:
    """Exercise structural fixture failures without relying on sibling repos."""
    cluster_spec_schema: dict[str, object] = {
        "type": "object",
        "properties": {
            "replicas": {"type": "integer", "default": 1},
            "kafkaPort": {"type": "integer", "default": 9092},
            "httpPort": {"type": "integer", "default": 9094},
            "raftPort": {"type": "integer", "default": 9095},
            "podAntiAffinity": {"type": "boolean", "default": False},
            "tolerations": {
                "type": "array",
                "items": {"type": "object"},
                "default": [],
            },
            "env": {"type": "array", "items": {"type": "object"}, "default": []},
            "tls": {
                "type": "object",
                "nullable": True,
                "properties": {
                    "enabled": {"type": "boolean"},
                    "secretName": {"type": "string"},
                    "mtlsEnabled": {"type": "boolean"},
                    "caSecretName": {"type": "string", "nullable": True},
                    "insecureSkipVerify": {"type": "boolean"},
                },
                "required": ["enabled", "secretName"],
            },
        },
    }
    cluster_crd = {
        "spec": {
            "group": "streamline.io",
            "names": {"kind": "StreamlineCluster"},
            "versions": [
                {
                    "name": "v1alpha1",
                    "served": True,
                    "schema": {
                        "openAPIV3Schema": {"properties": {"spec": cluster_spec_schema}}
                    },
                }
            ],
        }
    }
    topic_spec_schema: dict[str, object] = {
        "type": "object",
        "properties": {
            "clusterRef": {"type": "string"},
            "partitions": {"type": "integer", "default": 3},
            "replicationFactor": {"type": "integer", "default": 1},
            "retention": {
                "type": "object",
                "default": {
                    "retentionMs": -1,
                    "retentionBytes": -1,
                    "cleanupPolicy": "delete",
                },
                "properties": {
                    "retentionMs": {"type": "integer", "default": -1},
                    "retentionBytes": {"type": "integer", "default": -1},
                    "cleanupPolicy": {"type": "string", "default": "delete"},
                },
            },
            "compression": {
                "type": "object",
                "default": {"type": "producer"},
                "properties": {
                    "type": {"type": "string", "default": "producer"},
                },
            },
            "config": {
                "type": "object",
                "default": {
                    "minInsyncReplicas": None,
                    "maxMessageBytes": None,
                    "segmentBytes": None,
                    "indexIntervalBytes": None,
                    "flushIntervalMs": None,
                    "flushMessages": None,
                    "custom": {},
                },
                "properties": {
                    "minInsyncReplicas": {"type": "integer", "nullable": True},
                    "maxMessageBytes": {"type": "integer", "nullable": True},
                    "segmentBytes": {"type": "integer", "nullable": True},
                    "indexIntervalBytes": {"type": "integer", "nullable": True},
                    "flushIntervalMs": {"type": "integer", "nullable": True},
                    "flushMessages": {"type": "integer", "nullable": True},
                    "custom": {
                        "type": "object",
                        "default": {},
                        "additionalProperties": {"type": "string"},
                    },
                },
            },
        },
        "required": ["clusterRef"],
    }
    topic_crd = {
        "spec": {
            "group": "streamline.io",
            "names": {"kind": "StreamlineTopic"},
            "versions": [
                {
                    "name": "v1alpha1",
                    "served": True,
                    "schema": {
                        "openAPIV3Schema": {"properties": {"spec": topic_spec_schema}}
                    },
                }
            ],
        }
    }
    healthy = {
        "namespace": "sl-fixture",
        "streamlineClusters": {
            "pro": {
                "apiVersion": "streamline.io/v1alpha1",
                "kind": "StreamlineCluster",
                "metadata": {"name": "orders", "labels": {}, "annotations": {}},
                "spec": {
                    "replicas": 1,
                    "kafkaPort": 9092,
                    "httpPort": 9094,
                    "tls": {"enabled": True, "secretName": "orders-tls"},
                },
            }
        },
        "streamlineTopics": {
            "pro": {
                "apiVersion": "streamline.io/v1alpha1",
                "kind": "StreamlineTopic",
                "metadata": {
                    "name": "events",
                    "namespace": "sl-fixture",
                    "labels": {},
                },
                "spec": {
                    "clusterRef": "orders",
                    "partitions": 3,
                    "replicationFactor": 1,
                },
            }
        },
    }

    cases: list[tuple[str, object, str | None]] = [("healthy", healthy, None)]
    mutations = (
        ("unknown field", ("spec", "ghost"), True, "unknown field"),
        ("wrong type", ("spec", "replicas"), "1", "expected integer"),
    )
    for name, path, value, diagnostic in mutations:
        broken = copy.deepcopy(healthy)
        broken["streamlineClusters"]["pro"][path[0]][path[1]] = value
        cases.append((name, broken, diagnostic))

    missing_tls_secret = copy.deepcopy(healthy)
    del missing_tls_secret["streamlineClusters"]["pro"]["spec"]["tls"]["secretName"]
    cases.append(
        ("missing nested required field", missing_tls_secret, "required field")
    )
    empty = copy.deepcopy(healthy)
    empty["streamlineClusters"] = {}
    cases.append(("vacuous fixture", empty, "non-empty object"))

    explicit_topic_defaults = copy.deepcopy(healthy)
    explicit_topic_defaults["streamlineTopics"]["pro"]["spec"].update(
        {
            "retention": {
                "retentionMs": -1,
                "retentionBytes": -1,
                "cleanupPolicy": "delete",
            },
            "compression": {"type": "producer"},
            "config": {"maxMessageBytes": None, "custom": {}},
        }
    )
    cases.append(("explicit topic defaults", explicit_topic_defaults, None))

    topic_mutations = (
        ("topic unknown field", "ghost", True, "unknown field"),
        ("topic wrong type", "partitions", "3", "expected integer"),
    )
    for name, field, value, diagnostic in topic_mutations:
        broken = copy.deepcopy(healthy)
        broken["streamlineTopics"]["pro"]["spec"][field] = value
        cases.append((name, broken, diagnostic))

    missing_cluster_ref = copy.deepcopy(healthy)
    del missing_cluster_ref["streamlineTopics"]["pro"]["spec"]["clusterRef"]
    cases.append(
        ("missing topic required field", missing_cluster_ref, "required field")
    )

    empty_topics = copy.deepcopy(healthy)
    empty_topics["streamlineTopics"] = {}
    cases.append(("vacuous topic fixture", empty_topics, "non-empty object"))

    problems: list[str] = []
    for name, fixture, expected in cases:
        failures: list[str] = []
        clusters = validate_cluster_fixture(fixture, cluster_crd, failures)
        topics = validate_topic_fixture(fixture, topic_crd, failures)
        if expected is None:
            if failures or (clusters, topics) != (1, 1):
                problems.append(
                    f"{name}: expected one valid cluster and topic, got "
                    f"{clusters}/{topics}, {failures}"
                )
        elif not any(expected in failure for failure in failures):
            problems.append(
                f"{name}: expected diagnostic containing {expected!r}, got {failures}"
            )

    if problems:
        print("Cross-repository contract self-test failed:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print(f"Cross-repository contract self-test passed ({len(cases)} cases).")
    return 0


def check_go_run_filters(failures: list[str]) -> int:
    """Verify each template's `-run` filter selects real conformance tests.

    ``go test`` exits 0 when a ``-run`` pattern matches nothing, so a filter
    naming a test that does not exist turns the whole conformance gate into a
    silent no-op. Resolving the filter against the SDK's actual test functions
    is the only way to know the gate still selects something.
    """
    suite = WORKSPACE / GO_CONFORMANCE_SUITE
    if not suite.is_file():
        failures.append(f"missing file: {GO_CONFORMANCE_SUITE}")
        return 0

    names = GO_TEST_FUNCTION.findall(suite.read_text(encoding="utf-8"))
    if not names:
        failures.append(f"{GO_CONFORMANCE_SUITE}: declares no Test functions")
        return 0

    checked = 0
    for relative_path in GO_RUN_FILTER_SOURCES:
        path = WORKSPACE / relative_path
        if not path.is_file():
            failures.append(f"missing file: {relative_path}")
            continue
        filters = [
            pattern
            for command in GO_TEST_COMMAND.findall(path.read_text(encoding="utf-8"))
            for pattern in GO_RUN_FILTER.findall(command)
        ]
        if not filters:
            failures.append(
                f"{relative_path}: no `go test -run '<pattern>'` filter found; "
                "the Go conformance gate must select tests explicitly"
            )
            continue
        for pattern in filters:
            checked += 1
            try:
                # Go's -run is an unanchored RE2 match against the test name.
                compiled = re.compile(pattern)
            except re.error as error:
                failures.append(
                    f"{relative_path}: -run pattern {pattern!r} is not a valid "
                    f"regular expression: {error}"
                )
                continue
            matched = [name for name in names if compiled.search(name)]
            if not matched:
                failures.append(
                    f"{relative_path}: -run pattern {pattern!r} matches none of "
                    f"the {len(names)} tests in {GO_CONFORMANCE_SUITE}; "
                    "`go test` would exit 0 having run nothing"
                )
    return checked


def check_org_version_derivation(failures: list[str]) -> int:
    """Keep the org workflow version-neutral outside the shared matrix."""
    path = WORKSPACE / ORG_CONTRACTS_WORKFLOW
    if not path.is_file():
        failures.append(f"missing file: {ORG_CONTRACTS_WORKFLOW}")
        return 0
    content = path.read_text(encoding="utf-8")
    for pattern in (
        r"sync-version\.sh\s+[0-9]+\.[0-9]+\.[0-9]+",
        r"check-version-lockstep\.sh\s+--expect\s+[0-9]+\.[0-9]+\.[0-9]+",
    ):
        if re.search(pattern, content):
            failures.append(
                f"{ORG_CONTRACTS_WORKFLOW}: hardcodes a release version outside "
                "the shared version matrix"
            )
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Exercise the fixture/schema evaluator against synthetic cases",
    )
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()

    failures: list[str] = []
    for relative_path, patterns in CHECKS.items():
        path = WORKSPACE / relative_path
        if not path.is_file():
            failures.append(f"missing file: {relative_path}")
            continue
        content = path.read_text(encoding="utf-8")
        for pattern in patterns:
            if re.search(pattern, content) is None:
                failures.append(
                    f"{relative_path}: missing contract pattern {pattern!r}"
                )

    fixture_clusters, fixture_topics = check_cloud_operator_fixture(failures)
    namespace_access_contracts = check_control_plane_namespace_access(failures)
    run_filters = check_go_run_filters(failures)
    org_version_contracts = check_org_version_derivation(failures)

    if failures:
        print("Cross-repository contract check failed:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    print(
        f"Cross-repository contract check passed ({len(CHECKS)} files, "
        f"{fixture_clusters} cloud-generated StreamlineCluster fixture(s), "
        f"{fixture_topics} cloud-generated StreamlineTopic fixture(s), "
        f"{namespace_access_contracts} control-plane namespace access contract(s), "
        f"{run_filters} Go -run filter(s) resolved against the real suite, "
        f"{org_version_contracts} org version-derivation contract(s))."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
