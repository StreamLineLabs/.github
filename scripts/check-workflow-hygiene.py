#!/usr/bin/env python3
"""Check organization workflows and templates for release-readiness hygiene.

The checks are deliberately text-based so they run on a stock Python 3 with no
third-party YAML dependency, which keeps them usable in restricted CI runners.

Enforced invariants:

1. No mutable action references (``@master`` / ``@main``). A supply-chain gate
   cannot be trusted when the action it runs can change under it.
2. Every workflow declares ``permissions`` at the workflow level or on every
   job, so no job silently inherits a write-scoped default token.
3. No ``${{ github.event... }}`` / ``inputs`` interpolation inside ``run:``
   blocks, which is a shell-injection sink. Pass values through ``env:``.
4. Any ``run:`` block that reads ``$?`` after a pipeline sets ``pipefail`` (or
   uses ``PIPESTATUS``) as a real shell statement — a comment mentioning either
   does not count — otherwise the gate reads the exit status of the last
   pipeline element and silently fails open.
5. No ``cmd && break || sleep`` readiness loop. When every attempt fails, the
   loop simply ends, the last ``sleep`` succeeds, and the step reports success
   against a service that never came up.
6. No shell ``case`` branch that treats ``success`` and ``skipped`` as the same
   outcome. A skipped dependency can mean an upstream job failed, so workflows
   must explicitly prove a job was unselected before accepting ``skipped``.
7. No ``git config --global`` in workflow shell. Credentials embedded in URL
   rewrites otherwise persist in the runner's home directory for later steps.
8. Go test gates compile and actually run the suite. ``go test`` exits 0 when a
   ``-run`` pattern matches nothing and when a build tag excludes every test,
   so a live-server gate must pass ``-tags=integration`` and must not filter on
   a test name that does not exist. A ``go test -json`` capture must be
   consumed by an executed-test guard rather than trusted for its exit code.
9. No ``GH_TOKEN`` in a step that clones with git. ``GH_TOKEN`` is read by the
   ``gh`` CLI only; ``git clone`` ignores it, so its presence signals a clone
   that believes it is authenticated but is not.

Usage:
  scripts/check-workflow-hygiene.py            # check the repository
  scripts/check-workflow-hygiene.py --self-test
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_DIRS = (ROOT / ".github" / "workflows", ROOT / "workflow-templates")

USES_LINE = re.compile(r"uses:\s*(?P<ref>[^\s#]+)")
RUN_INTERPOLATION = re.compile(
    r"\$\{\{\s*("
    r"github\.(?:event[^}]*|head_ref|ref_name|actor|triggering_actor)"
    r"|inputs\.[^}]*"
    r"|needs\.[^.}\s]+\.outputs\.[^}]*"
    r")\s*\}\}"
)

# ``probe && break || sleep N`` inside a retry loop. On the final attempt the
# ``sleep`` is what sets the exit status, so an exhausted loop looks successful.
FAIL_OPEN_RETRY = re.compile(r"&&\s*break\s*\|\|")

# A summary gate must not collapse a successful job and a skipped dependency
# into one accepted branch. Selection-aware handling should use separate
# branches so an upstream failure cannot turn the whole workflow green.
FAIL_OPEN_SKIPPED = re.compile(
    r"(?m)^[ \t]*"
    r"(?=[^)\n]*\bsuccess\b)"
    r"(?=[^)\n]*\bskipped\b)"
    r"[A-Za-z0-9_*?\[\]-]+"
    r"(?:\s*\|\s*[A-Za-z0-9_*?\[\]-]+)+\s*\)"
)
GLOBAL_GIT_CONFIG = re.compile(r"\bgit\s+config\s+--global\b")

# `go test` invocations, and the pieces a live-server gate must carry.
GO_TEST = re.compile(r"\bgo\s+test\b")
# `go test` in *command* position: at the start of a line (optionally preceded
# by inline environment assignments) or after a shell operator. This avoids
# matching prose that merely mentions `go test`, such as the docstring of an
# embedded guard program.
GO_TEST_COMMAND = re.compile(
    r"(?m)(?:^|[|&;(]|\bthen\b|\bdo\b|\belse\b)\s*"
    r"(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*"
    r"go\s+test\b"
)
GO_TEST_TAGS_INTEGRATION = re.compile(r"-tags[= ]\S*\bintegration\b")
GO_TEST_JSON = re.compile(r"(?m)^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*go\s+test\b[^\n]*\s-json\b")
# A -run filter naming a test that does not exist matches nothing, and
# `go test` still exits 0. The Streamline Go SDK has no `TestConformance`:
# its conformance functions are TestP01_/TestC01_/TestG01_/... .
GO_TEST_NONEXISTENT_RUN = re.compile(r"-run\s+['\"]?\^?TestConformance")
# Any environment variable that only makes sense when a live Streamline server
# is under test. Their presence marks a `go test` step as a live-server gate.
STREAMLINE_LIVE_ENV = re.compile(
    r"\bSTREAMLINE_(?:BOOTSTRAP|HTTP|REQUIRE_INTEGRATION|SKIP_INTEGRATION)\b"
)
# Evidence that a captured `go test -json` stream is actually inspected.
EXECUTED_TEST_GUARD = re.compile(r"executed-test guard|count-executed-tests")

# `gh`-only credential handed to a step that clones with git.
GH_TOKEN_ASSIGNMENT = re.compile(r"(?m)^\s*GH_TOKEN\s*:")
GIT_CLONE_INVOCATION = re.compile(r"\bgit\s+clone\b|\bclone-all\.sh\b")

# ``set -o pipefail``, ``set -euo pipefail``, ``set -e -o pipefail`` and the
# ``+`` forms. The flag word immediately before ``pipefail`` must end in ``o``
# because ``-o`` is what consumes the option name.
PIPEFAIL_STATEMENT = re.compile(
    r"(?:^|[\s;&|(]|\bthen\b|\bdo\b|\belse\b)\s*set\s+(?:[-+][A-Za-z]+\s+)*[-+][A-Za-z]*o\s+pipefail\b"
)
# An actual expansion of the array, e.g. ``${PIPESTATUS[0]}`` or ``$PIPESTATUS``.
PIPESTATUS_EXPANSION = re.compile(r"\$\{?PIPESTATUS\b")
# A ``#`` comment marker: at the start of a line or preceded by whitespace.
SHELL_COMMENT = re.compile(r"(?:^|\s)#.*$")


def strip_shell_comments(block: str) -> str:
    """Return ``block`` with ``#`` comments removed from every line.

    Hygiene checks must key off executable shell, not prose: a comment that
    merely mentions ``pipefail`` does not enable it. Quoted ``#`` characters are
    stripped too, which can only make a check stricter, never fail open.
    """
    return "\n".join(SHELL_COMMENT.sub("", line) for line in block.splitlines())


def strip_full_line_shell_comments(block: str) -> str:
    """Drop comment-only lines while preserving executable quoted ``#`` text.

    Bad-pattern checks must see shell code such as
    ``echo "phase # probe" && break || sleep``. Removing everything after the
    quoted hash would hide the fail-open retry. Full-line prose comments can be
    discarded safely and avoid false positives in documentation.
    """
    return "\n".join(
        line for line in block.splitlines() if not line.lstrip().startswith("#")
    )


def enables_pipefail(block: str) -> bool:
    """True when the block actually enables pipefail or reads ``PIPESTATUS``."""
    code = strip_shell_comments(block)
    return bool(PIPEFAIL_STATEMENT.search(code) or PIPESTATUS_EXPANSION.search(code))


def workflow_files() -> list[Path]:
    files: list[Path] = []
    for directory in WORKFLOW_DIRS:
        if directory.is_dir():
            files.extend(sorted(directory.glob("*.yml")))
            files.extend(sorted(directory.glob("*.yaml")))
    return files


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def run_blocks(lines: list[str]) -> list[tuple[int, str]]:
    """Return ``(1-based start line, block text)`` for every ``run:`` block."""
    blocks: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if re.fullmatch(r"-?\s*run:\s*[|>][-+]?\d*(?:\s+#.*)?", stripped):
            base = indent_of(line)
            start = index
            body: list[str] = []
            index += 1
            while index < len(lines):
                candidate = lines[index]
                if candidate.strip() and indent_of(candidate) <= base:
                    break
                body.append(candidate)
                index += 1
            blocks.append((start + 1, "\n".join(body)))
            continue
        if stripped.startswith("run:") or stripped.startswith("- run:"):
            blocks.append((index + 1, stripped.split("run:", 1)[1]))
        index += 1
    return blocks


def check_mutable_refs(relative: str, content: str, failures: list[str]) -> None:
    for number, line in enumerate(content.splitlines(), start=1):
        match = USES_LINE.search(line)
        if not match:
            continue
        ref = match.group("ref").strip("'\"")
        if ref.endswith("@master") or ref.endswith("@main"):
            failures.append(
                f"{relative}:{number}: mutable action reference {ref!r}; "
                "use a released tag or a commit SHA"
            )


def check_permissions(relative: str, content: str, failures: list[str]) -> None:
    lines = content.splitlines()
    if any(re.match(r"^permissions:\s*$|^permissions:\s+\S", line) for line in lines):
        return

    jobs_start = None
    for number, line in enumerate(lines):
        if re.match(r"^jobs:\s*$", line):
            jobs_start = number
            break
    if jobs_start is None:
        failures.append(f"{relative}: no jobs: block found")
        return

    job_name: str | None = None
    job_indent = 0
    seen_permissions = False
    jobs: list[tuple[str, bool]] = []
    for line in lines[jobs_start + 1 :]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = indent_of(line)
        if indent == 0:
            break
        if job_name is None or indent <= job_indent:
            if re.match(r"^\s*[A-Za-z0-9_-]+:\s*$", line):
                if job_name is not None:
                    jobs.append((job_name, seen_permissions))
                job_name = line.strip().rstrip(":")
                job_indent = indent
                seen_permissions = False
                continue
        if job_name is not None and re.match(r"^\s*permissions:", line):
            seen_permissions = True
    if job_name is not None:
        jobs.append((job_name, seen_permissions))

    for name, has_permissions in jobs:
        if not has_permissions:
            failures.append(
                f"{relative}: job {name!r} has no permissions and no workflow-level "
                "permissions block"
            )


def check_run_blocks(relative: str, content: str, failures: list[str]) -> None:
    lines = content.splitlines()
    for start, block in run_blocks(lines):
        for match in RUN_INTERPOLATION.finditer(block):
            failures.append(
                f"{relative}:{start}: run block interpolates "
                f"${{{{ {match.group(1).strip()} }}}}; pass it through env: instead"
            )
        if "$?" in block and "|" in block:
            pipeline_lines = [
                line
                for line in block.splitlines()
                if "|" in line and not line.strip().startswith("#")
            ]
            if pipeline_lines and not enables_pipefail(block):
                failures.append(
                    f"{relative}:{start}: run block reads $? after a pipeline "
                    "without pipefail/PIPESTATUS; the exit status would be ignored"
                )
        executable_lines = strip_full_line_shell_comments(block)
        if FAIL_OPEN_RETRY.search(executable_lines):
            failures.append(
                f"{relative}:{start}: run block uses a "
                "'probe && break || sleep' retry loop, which reports success "
                "when every attempt fails; fail explicitly after the loop"
            )
        if FAIL_OPEN_SKIPPED.search(executable_lines):
            failures.append(
                f"{relative}:{start}: run block treats success and skipped as "
                "equivalent; accept skipped only after proving the job was "
                "intentionally unselected"
            )
        if GLOBAL_GIT_CONFIG.search(executable_lines):
            failures.append(
                f"{relative}:{start}: run block uses `git config --global`; "
                "use process-scoped GIT_CONFIG_* variables or repository-local "
                "configuration so credentials cannot persist across steps"
            )


def check_go_test_gates(relative: str, content: str, failures: list[str]) -> None:
    """Reject `go test` gates that can report success without running tests.

    Two distinct fail-open modes are covered:

    * A ``-run`` pattern that matches nothing. ``go test`` prints a warning and
      exits 0, so a filter naming a non-existent test turns a conformance gate
      into a no-op.
    * A missing ``-tags=integration``. The Streamline Go SDK's live-server
      suite is behind ``//go:build integration``; without the tag it is not
      compiled at all and ``go test ./...`` passes having proved nothing.

    A ``go test -json`` capture must also be consumed by an executed-test
    guard, because the JSON stream exists precisely so the exit code alone is
    not what decides the outcome.
    """
    lines = content.splitlines()
    live_server_gate = STREAMLINE_LIVE_ENV.search(content) is not None
    has_guard = EXECUTED_TEST_GUARD.search(content) is not None

    for number, line in enumerate(lines, start=1):
        if GO_TEST.search(line) and GO_TEST_NONEXISTENT_RUN.search(line):
            failures.append(
                f"{relative}:{number}: `go test -run TestConformance` matches no "
                "test in the Streamline Go SDK (its conformance tests are named "
                "TestP01_/TestC01_/TestG01_/...); a filter that matches nothing "
                "exits 0 and proves nothing"
            )

    for start, block in run_blocks(lines):
        code = strip_full_line_shell_comments(block)
        # Only shell that actually invokes `go test` is a gate. Prose that
        # mentions it — for example the docstring of an embedded guard
        # program — must not be mistaken for an untagged invocation.
        if not GO_TEST_COMMAND.search(code):
            continue
        if live_server_gate and not GO_TEST_TAGS_INTEGRATION.search(code):
            failures.append(
                f"{relative}:{start}: `go test` in a live-server gate without "
                "`-tags=integration`; the tagged suite would not be compiled and "
                "the step would pass without running it"
            )
        if GO_TEST_JSON.search(code) and not has_guard:
            failures.append(
                f"{relative}:{start}: `go test -json` output is captured but no "
                "executed-test guard consumes it; a zero/no-matching-test run "
                "would still report success"
            )


def check_clone_credentials(relative: str, content: str, failures: list[str]) -> None:
    """Reject ``GH_TOKEN`` in a workflow that clones with git.

    ``GH_TOKEN`` is consumed by the ``gh`` CLI. ``git clone`` never reads it, so
    supplying it alongside a clone produces an anonymous clone that looks
    authenticated: public repositories succeed and private ones fail with a
    confusing "repository not found".
    """
    if not GIT_CLONE_INVOCATION.search(content):
        return
    for number, line in enumerate(content.splitlines(), start=1):
        if GH_TOKEN_ASSIGNMENT.match(line):
            failures.append(
                f"{relative}:{number}: GH_TOKEN is set in a workflow that clones "
                "with git, but `git clone` only reads it via an explicit URL "
                "rewrite; use clone-all.sh --auth token with an org-scoped "
                "ORG_REPO_TOKEN, or clone public repositories with no credentials"
            )


def check_content(relative: str, content: str) -> list[str]:
    failures: list[str] = []
    check_mutable_refs(relative, content, failures)
    check_permissions(relative, content, failures)
    check_run_blocks(relative, content, failures)
    check_go_test_gates(relative, content, failures)
    check_clone_credentials(relative, content, failures)
    return failures


def self_test() -> int:
    cases: list[tuple[str, str, bool]] = [
        (
            "mutable ref",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - uses: dtolnay/rust-toolchain@master\n",
            False,
        ),
        (
            "pinned ref",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - uses: dtolnay/rust-toolchain@stable\n",
            True,
        ),
        (
            "missing job permissions",
            "jobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n",
            False,
        ),
        (
            "job level permissions",
            "jobs:\n  a:\n    runs-on: ubuntu-latest\n    permissions:\n"
            "      contents: read\n    steps:\n      - run: echo hi\n",
            True,
        ),
        (
            "one job missing permissions",
            "jobs:\n  a:\n    permissions:\n      contents: read\n    steps:\n"
            "      - run: echo a\n  b:\n    steps:\n      - run: echo b\n",
            False,
        ),
        (
            "run interpolation",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          echo ${{ github.event.inputs.strict }}\n",
            False,
        ),
        (
            "head ref interpolation",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          echo \"${{ github.head_ref }}\"\n",
            False,
        ),
        (
            "needs output interpolation",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          deploy \"${{ needs.build.outputs.image }}\"\n",
            False,
        ),
        (
            "run via env",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - env:\n          STRICT: ${{ github.event.inputs.strict }}\n"
            "        run: |\n          echo \"$STRICT\"\n",
            True,
        ),
        (
            "pipeline exit status without pipefail",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set +e\n          check.sh | tee out.txt\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            False,
        ),
        (
            "pipeline exit status with pipefail",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set +e\n          set -o pipefail\n"
            "          check.sh | tee out.txt\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            True,
        ),
        (
            "pipeline exit status with combined pipefail flags",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set -euo pipefail\n          set +e\n"
            "          check.sh | tee out.txt\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            True,
        ),
        (
            "pipeline exit status with PIPESTATUS",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set +e\n"
            "          check.sh | tee out.txt\n"
            "          status=${PIPESTATUS[0]}\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            True,
        ),
        (
            # Regression: a comment mentioning pipefail is not a shell statement
            # enabling it, so the gate must still fail closed.
            "pipeline exit status with pipefail only in a comment",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set +e\n"
            "          # pipefail is required here or PIPESTATUS must be read\n"
            "          check.sh | tee out.txt\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            False,
        ),
        (
            "pipeline exit status with a trailing pipefail comment only",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set +e  # remember pipefail\n"
            "          check.sh | tee out.txt\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            False,
        ),
        (
            "pipeline exit status with a documented pipefail statement",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set +e\n"
            "          # pipefail keeps the checker exit status observable\n"
            "          set -o pipefail  # not just prose\n"
            "          check.sh | tee out.txt\n"
            "          echo \"exit=$?\" >> \"$GITHUB_OUTPUT\"\n",
            True,
        ),
        (
            # Regression: an exhausted readiness loop must not report success.
            "fail-open readiness loop",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          for i in $(seq 1 30); do\n"
            "            curl -sf http://localhost:9094/health/live && break || sleep 2\n"
            "          done\n",
            False,
        ),
        (
            "fail-open readiness loop mentioned only in a comment",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n"
            "          # never write: probe && break || sleep 2\n"
            "          ./wait-for-health.sh\n",
            True,
        ),
        (
            "readiness loop that fails closed",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n          set -euo pipefail\n"
            "          for _ in $(seq 1 30); do\n"
            "            if curl -sf http://localhost:9094/health/live; then\n"
            "              exit 0\n            fi\n            sleep 2\n          done\n"
            "          echo \"::error::server never became healthy\"\n          exit 1\n",
            True,
        ),
        (
            "summary accepts skipped as success",
            "permissions:\n  contents: read\njobs:\n  summary:\n    steps:\n"
            "      - run: |\n          case \"$result\" in\n"
            "            success|skipped) ;;\n"
            "            *) exit 1 ;;\n"
            "          esac\n",
            False,
        ),
        (
            "summary accepts success after skipped",
            "permissions:\n  contents: read\njobs:\n  summary:\n    steps:\n"
            "      - run: |\n          case \"$result\" in\n"
            "            skipped|success) ;;\n"
            "            *) exit 1 ;;\n"
            "          esac\n",
            False,
        ),
        (
            "summary accepts skipped among several successful outcomes",
            "permissions:\n  contents: read\njobs:\n  summary:\n    steps:\n"
            "      - run: |\n          case \"$result\" in\n"
            "            success|skipped|neutral) ;;\n"
            "            *) exit 1 ;;\n"
            "          esac\n",
            False,
        ),
        (
            "selection-aware skipped handling",
            "permissions:\n  contents: read\njobs:\n  summary:\n    steps:\n"
            "      - run: |\n          if selected \"$sdk\"; then\n"
            "            [ \"$result\" = success ] || exit 1\n"
            "          else\n"
            "            [ \"$result\" = skipped ] || exit 1\n"
            "          fi\n",
            True,
        ),
        (
            "fail-open retry after quoted hash",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n"
            "          echo \"phase # probe\" && break || sleep 2\n",
            False,
        ),
        (
            "global git credential rewrite",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n"
            "          git config --global url.\"https://token@github.com/\".insteadOf https://github.com/\n",
            False,
        ),
        (
            "process-scoped git credential rewrite",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: |\n"
            "          GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=\"$key\" GIT_CONFIG_VALUE_0=https://github.com/ git clone https://github.com/org/repo\n",
            True,
        ),
        (
            "commented run block header is still scanned",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: | # multi-line shell\n"
            "          curl -sf http://localhost/health && break || sleep 2\n",
            False,
        ),
        (
            "go test filtered on a non-existent conformance test",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: go test -v -tags=conformance -run TestConformance ./...\n",
            False,
        ),
        (
            "go test live gate without the integration tag",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - env:\n          STREAMLINE_BOOTSTRAP: localhost:9092\n"
            "        run: go test -v -count=1 ./...\n",
            False,
        ),
        (
            "go test live gate with the integration tag",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - env:\n          STREAMLINE_BOOTSTRAP: localhost:9092\n"
            "          STREAMLINE_REQUIRE_INTEGRATION: 'true'\n"
            "        run: go test -count=1 -tags=integration -run 'Test[PCG][0-9]' ./...\n",
            True,
        ),
        (
            "go test without a live server needs no tag",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: go test ./...\n",
            True,
        ),
        (
            "captured go test -json with no executed-test guard",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - env:\n          STREAMLINE_REQUIRE_INTEGRATION: 'true'\n"
            "        run: |\n"
            "          go test -json -tags=integration ./... | tee out.json\n",
            False,
        ),
        (
            "captured go test -json consumed by a guard",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - env:\n          STREAMLINE_REQUIRE_INTEGRATION: 'true'\n"
            "        run: |\n"
            "          go test -json -tags=integration ./... | tee out.json\n"
            "      - run: |\n"
            "          echo 'executed-test guard'\n",
            True,
        ),
        (
            "gh token supplied to a git clone step",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - env:\n          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}\n"
            "        run: bash scripts/clone-all.sh --dir .\n",
            False,
        ),
        (
            "clone without credentials",
            "permissions:\n  contents: read\njobs:\n  a:\n    steps:\n"
            "      - run: bash scripts/clone-all.sh --dir . --auth public\n",
            True,
        ),
    ]

    problems: list[str] = []
    for name, content, should_pass in cases:
        failures = check_content(f"<{name}>", content)
        if should_pass and failures:
            problems.append(f"{name}: expected clean, got {failures}")
        if not should_pass and not failures:
            problems.append(f"{name}: expected a failure, got none")

    if problems:
        print("Workflow hygiene self-test failed:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print(f"Workflow hygiene self-test passed ({len(cases)} cases).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run the checker against its own fixtures instead of the repository",
    )
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    files = workflow_files()
    if not files:
        print("Workflow hygiene check failed: no workflow files found", file=sys.stderr)
        return 1

    failures: list[str] = []
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as error:
            failures.append(f"{relative}: could not read file: {error}")
            continue
        failures.extend(check_content(relative, content))

    if failures:
        print("Workflow hygiene check failed:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    print(f"Workflow hygiene check passed ({len(files)} workflow files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
