#!/usr/bin/env python3
"""Execute the guards embedded in workflow templates against fixture streams.

Reviewing a workflow by eye proves nothing: the shell in a ``run:`` block is
only executed on a real runner, where a broken guard fails open silently. This
harness extracts the guard steps *verbatim* from the shipped templates and runs
them under ``bash`` against synthetic fixtures, so the code that CI will run is
the code that is tested here.

Covered guards:

* ``GO_TEST_GUARD_PY`` — the Go conformance executed-test guard. A ``go test``
  run that compiled no tests (missing ``-tags=integration``), matched no tests
  (a ``-run`` pattern such as the non-existent ``TestConformance``), skipped
  everything (the server never came up), was served from the test cache, or was
  truncated must fail rather than report success.
* ``clone-all.sh`` credential handling — a public clone must carry no
  credentials, and the token mode must fail closed when its token is absent
  instead of silently falling back to an unauthenticated clone.

Usage:
  scripts/test-workflow-guards.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HYGIENE = ROOT / "scripts" / "check-workflow-hygiene.py"
CLONE_ALL = ROOT / "scripts" / "clone-all.sh"

# Templates that must embed the Go executed-test guard, and the marker that
# delimits the embedded program.
GO_GUARD_TEMPLATES = (
    ROOT / "workflow-templates" / "sdk-conformance.yml",
    ROOT / "workflow-templates" / "cross-repo-integration.yml",
)
GO_GUARD_MARKER = "GO_TEST_GUARD_PY"

# Conformance function names the guard's threshold is derived from. The fake
# repository below declares exactly these, so `min` is deterministic.
FIXTURE_TESTS = (
    "TestP01_SimpleProduce",
    "TestP02_KeyedProduce",
    "TestC01_Subscribe",
    "TestG01_JoinGroup",
    "TestD01_CreateTopic",
)


def load_hygiene():
    """Load the hygiene checker so its ``run:`` block parser can be reused."""
    spec = importlib.util.spec_from_file_location("workflow_hygiene", HYGIENE)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load scripts/check-workflow-hygiene.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def guard_blocks(hygiene, path: Path, marker: str) -> list[str]:
    """Return every dedented ``run:`` block in ``path`` containing ``marker``."""
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks = []
    for _, block in hygiene.run_blocks(lines):
        if marker in block:
            blocks.append(textwrap.dedent(block).strip("\n"))
    return blocks


def go_test_events(
    tests: tuple[str, ...],
    action: str = "pass",
    package: str = "github.com/streamlinelabs/streamline-go-sdk",
    terminal: str | None = "pass",
    cached: bool = False,
) -> str:
    """Render a synthetic ``go test -json`` stream."""
    events: list[dict[str, object]] = []
    for test in tests:
        events.append({"Action": "run", "Package": package, "Test": test})
        events.append(
            {"Action": action, "Package": package, "Test": test, "Elapsed": 0.01}
        )
    if cached:
        events.append({"Action": "output", "Package": package, "Output": "ok\t(cached)\n"})
    if terminal is not None:
        events.append({"Action": terminal, "Package": package, "Elapsed": 0.5})
    return "".join(json.dumps(event) + "\n" for event in events)


def run_go_guard(block: str, stream: str | None, declared: tuple[str, ...]) -> int:
    """Run an extracted guard block against a fixture, returning its exit code.

    The block is executed exactly as written, in a directory that mimics a Go
    SDK checkout: a ``conformance_test.go`` declaring ``declared`` test
    functions (which is where the guard derives its minimum from) and a
    ``$RUNNER_TEMP/go-conformance.json`` capture.
    """
    with tempfile.TemporaryDirectory() as temporary:
        workdir = Path(temporary) / "repo"
        runner_temp = Path(temporary) / "runner"
        workdir.mkdir()
        runner_temp.mkdir()

        source = ["//go:build integration", "", "package streamline_test", ""]
        source += [f"func {name}(t *testing.T) {{}}" for name in declared]
        (workdir / "conformance_test.go").write_text(
            "\n".join(source) + "\n", encoding="utf-8"
        )

        if stream is not None:
            (runner_temp / "go-conformance.json").write_text(stream, encoding="utf-8")

        environment = dict(os.environ, RUNNER_TEMP=str(runner_temp))
        result = subprocess.run(
            ["bash", "-c", block],
            cwd=workdir,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        if os.environ.get("WORKFLOW_GUARD_DEBUG"):
            print(result.stdout, result.stderr, file=sys.stderr)
        return result.returncode


def check_go_guard(hygiene, problems: list[str]) -> int:
    """Verify the Go executed-test guard exists, matches, and fails closed."""
    extracted: dict[Path, str] = {}
    for template in GO_GUARD_TEMPLATES:
        blocks = guard_blocks(hygiene, template, GO_GUARD_MARKER)
        relative = template.relative_to(ROOT).as_posix()
        if len(blocks) != 1:
            problems.append(
                f"{relative}: expected exactly one {GO_GUARD_MARKER} run block, "
                f"found {len(blocks)}"
            )
            continue
        extracted[template] = blocks[0]

    if len(extracted) != len(GO_GUARD_TEMPLATES):
        return 0

    # Drift between the two copies would mean one template silently enforces
    # less than the other.
    unique = set(extracted.values())
    if len(unique) != 1:
        problems.append(
            "the Go executed-test guard has drifted between "
            f"{[path.name for path in extracted]}; the embedded programs differ"
        )
        return 0

    block = next(iter(unique))
    healthy = go_test_events(FIXTURE_TESTS)

    cases: list[tuple[str, str | None, tuple[str, ...], int]] = [
        # name, go test -json stream, declared tests, expected exit code
        ("healthy run", healthy, FIXTURE_TESTS, 0),
        (
            "more executed than declared",
            go_test_events(FIXTURE_TESTS),
            FIXTURE_TESTS[:2],
            0,
        ),
        # A -run pattern that matches nothing (for example the non-existent
        # TestConformance) produces a package result and no test events.
        ("no matching tests", go_test_events((), terminal="pass"), FIXTURE_TESTS, 1),
        (
            "every test skipped",
            go_test_events(FIXTURE_TESTS, action="skip"),
            FIXTURE_TESTS,
            1,
        ),
        (
            "failing test",
            go_test_events(FIXTURE_TESTS, action="fail", terminal="fail"),
            FIXTURE_TESTS,
            1,
        ),
        (
            "fewer executed than declared",
            go_test_events(FIXTURE_TESTS[:2]),
            FIXTURE_TESTS,
            1,
        ),
        (
            "cached package result",
            go_test_events(FIXTURE_TESTS, cached=True),
            FIXTURE_TESTS,
            1,
        ),
        (
            "truncated stream",
            go_test_events(FIXTURE_TESTS, terminal=None),
            FIXTURE_TESTS,
            1,
        ),
        ("empty capture", "", FIXTURE_TESTS, 1),
        ("missing capture", None, FIXTURE_TESTS, 1),
        # An empty conformance_test.go means the threshold cannot be derived;
        # the guard must fail instead of defaulting to zero.
        ("no declared conformance tests", healthy, (), 1),
    ]

    for name, stream, declared, expected in cases:
        actual = run_go_guard(block, stream, declared)
        if actual != expected:
            problems.append(
                f"Go executed-test guard / {name}: expected exit {expected}, "
                f"got {actual}"
            )
    return len(cases)


def fake_git(directory: Path) -> None:
    """Install a `git` stub that records its environment instead of cloning.

    The stub lets the clone script's credential handling be exercised with no
    network access and no real repository: it appends every ``GIT_*`` variable
    visible to each invocation, so the test can assert on the effective
    process-scoped configuration.
    """
    log = directory / "git-invocations.log"
    script = directory / "git"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f'log="{log}"\n'
        'printf "argv=%s\\n" "$*" >> "$log"\n'
        'env | grep "^GIT_" | sort | sed "s/^/env /" >> "$log" || true\n'
        'printf -- "---\\n" >> "$log"\n'
        "exit 0\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run_clone_all(arguments: list[str], environment: dict[str, str]) -> tuple[int, str, str]:
    """Run clone-all.sh with a stubbed `git`, returning exit code and the log."""
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        bin_dir = directory / "bin"
        bin_dir.mkdir()
        fake_git(bin_dir)
        target = directory / "workspace"
        target.mkdir()

        env = dict(os.environ)
        env.pop("ORG_REPO_TOKEN", None)
        env.update(environment)
        env["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"

        result = subprocess.run(
            ["bash", str(CLONE_ALL), "--dir", str(target), "--jobs", "1", *arguments],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        log_path = bin_dir / "git-invocations.log"
        log = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        return result.returncode, log, result.stdout + result.stderr


def check_clone_credentials(problems: list[str]) -> int:
    """Verify public clones carry no credentials and token mode fails closed."""
    checks = 0

    # 1. The default (public) mode must clone the requested repository with no
    #    credential material anywhere in git's effective environment.
    checks += 1
    code, log, output = run_clone_all(["--repos", "streamline-go-sdk"], {})
    if code != 0:
        problems.append(f"clone-all public mode should succeed, exited {code}: {output}")
    elif "x-access-token" in log or "insteadOf" in log:
        problems.append(
            "clone-all public mode configured a credential rewrite; public "
            "repositories must be cloned with no credentials"
        )
    elif "https://github.com/streamlinelabs/streamline-go-sdk.git" not in log:
        problems.append(f"clone-all did not clone the requested repo; log:\n{log}")

    # 2. Public mode must disable interactive prompting and ambient credential
    #    helpers, so a private repository fails fast instead of hanging a runner
    #    or silently succeeding on a stray machine credential.
    checks += 1
    if "GIT_TERMINAL_PROMPT=0" not in log:
        problems.append(
            "clone-all public mode must set GIT_TERMINAL_PROMPT=0 so a private "
            "repository fails closed instead of blocking on a credential prompt"
        )
    checks += 1
    if "GIT_CONFIG_KEY_0=credential.helper" not in log:
        problems.append(
            "clone-all must neutralise ambient credential helpers so 'public' "
            "really means an anonymous clone"
        )

    # 3. --repos must restrict the clone set to what was requested.
    checks += 1
    if "streamline-python-sdk" in log:
        problems.append("clone-all --repos cloned a repository that was not requested")

    # 4. An inherited GIT_CONFIG_* rewrite from a caller must not leak into a
    #    public clone.
    checks += 1
    code, log, output = run_clone_all(
        ["--repos", "streamline-go-sdk"],
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "url.https://x-access-token:inherited@github.com/.insteadOf",
            "GIT_CONFIG_VALUE_0": "https://github.com/",
        },
    )
    if code != 0:
        problems.append(f"clone-all should ignore an inherited rewrite, exited {code}")
    elif "inherited" in log:
        problems.append(
            "clone-all public mode inherited a caller's credential rewrite; "
            "'public' must not silently authenticate"
        )

    # 5. Token mode must fail closed when the named token is absent, rather
    #    than silently degrading to an unauthenticated clone.
    checks += 1
    code, log, output = run_clone_all(
        ["--repos", "streamline-go-sdk", "--auth", "token"], {}
    )
    if code == 0:
        problems.append(
            "clone-all --auth token must fail when ORG_REPO_TOKEN is unset; "
            "github.token cannot clone private organization repositories"
        )
    elif "argv=clone" in log:
        problems.append("clone-all --auth token attempted a clone without a token")

    # 6. Token mode with a token must install a process-scoped rewrite and must
    #    never write to the global git configuration.
    checks += 1
    code, log, output = run_clone_all(
        ["--repos", "streamline-go-sdk", "--auth", "token"],
        {"ORG_REPO_TOKEN": "fixture-token"},
    )
    if code != 0:
        problems.append(f"clone-all --auth token with a token failed: {output}")
    elif "GIT_CONFIG_COUNT=2" not in log:
        problems.append("clone-all --auth token did not set a process-scoped rewrite")
    elif "x-access-token:fixture-token@github.com" not in log:
        problems.append("clone-all --auth token did not apply the token rewrite")
    checks += 1
    if "config --global" in log or "--global" in output:
        problems.append("clone-all wrote credentials to the global git config")

    # 7. auto mode degrades to a public clone when no token is configured, and
    #    authenticates when one is.
    checks += 1
    code, log, _ = run_clone_all(["--repos", "streamline-go-sdk", "--auth", "auto"], {})
    if code != 0 or "insteadOf" in log:
        problems.append("clone-all --auth auto should clone publicly without a token")
    checks += 1
    code, log, _ = run_clone_all(
        ["--repos", "streamline-go-sdk", "--auth", "auto"],
        {"ORG_REPO_TOKEN": "fixture-token"},
    )
    if code != 0 or "x-access-token:fixture-token@github.com" not in log:
        problems.append("clone-all --auth auto should authenticate when a token is set")

    # 8. An unknown --auth mode must be rejected rather than assumed.
    checks += 1
    code, _, _ = run_clone_all(["--repos", "streamline-go-sdk", "--auth", "maybe"], {})
    if code == 0:
        problems.append("clone-all accepted an unknown --auth mode")

    # 9. An unknown repository name must be rejected: a typo must not silently
    #    narrow a parity run to fewer repositories than requested.
    checks += 1
    code, _, _ = run_clone_all(["--repos", "streamline-typo-sdk"], {})
    if code == 0:
        problems.append("clone-all accepted an unknown repository in --repos")

    return checks


def main() -> int:
    if shutil.which("bash") is None:
        print("bash is required to execute workflow guards", file=sys.stderr)
        return 1

    hygiene = load_hygiene()
    problems: list[str] = []

    total = check_go_guard(hygiene, problems)
    total += check_clone_credentials(problems)

    if problems:
        print("Workflow guard tests failed:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(f"Workflow guard tests passed ({total} cases).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
