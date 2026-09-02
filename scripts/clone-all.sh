#!/usr/bin/env bash
# Clone (or update) StreamlineLabs repositories into the parent directory in
# parallel. Idempotent — safe to re-run.
#
# Usage:
#   .github/scripts/clone-all.sh                    # clone via HTTPS into ../
#   .github/scripts/clone-all.sh --ssh              # clone via SSH
#   .github/scripts/clone-all.sh --dir /path        # clone into a specific dir
#   .github/scripts/clone-all.sh --jobs 4           # cap parallelism
#   .github/scripts/clone-all.sh --repos a,b        # only these repositories
#   .github/scripts/clone-all.sh --auth token       # require $ORG_REPO_TOKEN
#   .github/scripts/clone-all.sh --auth auto        # use the token if present
#   .github/scripts/clone-all.sh --token-env NAME   # read the token from NAME
#   .github/scripts/clone-all.sh --list-repos       # print the selection
#   .github/scripts/clone-all.sh --dry-run          # print what would happen
#
# Authentication
#   Plain `git clone` does not read $GH_TOKEN — that variable is only consumed
#   by the `gh` CLI. Passing it and hoping for the best yields an anonymous
#   clone, which succeeds for public repositories and fails confusingly for
#   private ones. The modes below are therefore explicit:
#
#     public (default)  Clone anonymously. Ambient credential helpers and
#                       interactive prompts are disabled, so a private
#                       repository fails immediately instead of silently
#                       picking up a stray credential or hanging a CI runner.
#     token             Require a non-empty personal/app token in $ORG_REPO_TOKEN
#                       (or --token-env NAME) and fail closed when it is absent.
#     auto              Use the token when one is provided, else clone publicly.
#
#   In token modes the credential is installed via process-scoped
#   GIT_CONFIG_COUNT/GIT_CONFIG_KEY_n/GIT_CONFIG_VALUE_n variables. Nothing is
#   ever written to ~/.gitconfig, so the token cannot outlive this process or
#   leak into later CI steps.
#
#   The repository-scoped GITHUB_TOKEN (`github.token`) is deliberately not
#   accepted: it cannot read other repositories in the organization, so using
#   it would only disguise an anonymous clone as an authenticated one.
#
# Exit codes:
#   0 = all repos cloned/updated successfully
#   1 = at least one repo failed (see logs)
#   2 = invalid usage

set -euo pipefail

ORG="streamlinelabs"
REPOS=(
  streamline
  streamline-go-sdk
  streamline-python-sdk
  streamline-node-sdk
  streamline-java-sdk
  streamline-rust-sdk
  streamline-dotnet-sdk
  streamline-kotlin-sdk
  streamline-swift-sdk
  streamline-wasm-sdk
  streamline-browser-sdk
  streamline-operator
  terraform-provider-streamline
  streamline-deploy
  streamline-docs
  streamline-vscode
  streamline-desktop
  streamline-marketplace
  streamline-cloud
  homebrew-tap
  .github
)

PROTOCOL="https"
TARGET_DIR=""
JOBS=8
DRY_RUN=false
AUTH_MODE="public"
TOKEN_ENV="ORG_REPO_TOKEN"
LIST_ONLY=false
SELECTED=""

while [ $# -gt 0 ]; do
  case "$1" in
    --ssh)      PROTOCOL="ssh" ;;
    --https)    PROTOCOL="https" ;;
    --dir)      TARGET_DIR="${2:?--dir requires a path}"; shift ;;
    --jobs)     JOBS="${2:?--jobs requires a number}"; shift ;;
    --repos)    SELECTED="${2:?--repos requires a comma or space separated list}"; shift ;;
    --auth)     AUTH_MODE="${2:?--auth requires public|token|auto}"; shift ;;
    --token-env) TOKEN_ENV="${2:?--token-env requires a variable name}"; shift ;;
    --list-repos) LIST_ONLY=true ;;
    --dry-run)  DRY_RUN=true ;;
    -h|--help)
      sed -n '2,40p' "$0" | sed 's/^# \?//'
      exit 0
      ;;
    *)
      echo "error: unknown option: $1" >&2
      exit 2
      ;;
  esac
  shift
done

case "$AUTH_MODE" in
  public|token|auto) ;;
  *)
    echo "error: --auth must be one of: public, token, auto (got '$AUTH_MODE')" >&2
    exit 2
    ;;
esac

case "$JOBS" in
  ''|*[!0-9]*)
    echo "error: --jobs must be a positive integer (got '$JOBS')" >&2
    exit 2
    ;;
esac

# Narrow the clone set when --repos is given. Cloning only what a job actually
# needs keeps a parity or contract run from depending on repositories it never
# reads — and, in public mode, from failing on unrelated private ones.
if [ -n "$SELECTED" ]; then
  requested=()
  # Accept both comma and whitespace separators. The `|| [ -n "$name" ]`
  # guard keeps the final entry when the stream has no trailing newline.
  while IFS= read -r name || [ -n "$name" ]; do
    [ -n "$name" ] || continue
    requested+=("$name")
  done < <(printf '%s\n' "$SELECTED" | tr ',' '\n' | tr -s '[:space:]' '\n')

  if [ "${#requested[@]}" -eq 0 ]; then
    echo "error: --repos was given but selected no repositories" >&2
    exit 2
  fi

  selected_repos=()
  for name in "${requested[@]}"; do
    matched=false
    for known in "${REPOS[@]}"; do
      if [ "$name" = "$known" ]; then
        matched=true
        break
      fi
    done
    # A typo must not quietly shrink the clone set: the caller would then
    # verify fewer repositories than it believes it is verifying.
    if [ "$matched" != true ]; then
      echo "error: unknown repository in --repos: '$name'" >&2
      echo "       known repositories: ${REPOS[*]}" >&2
      exit 2
    fi
    selected_repos+=("$name")
  done
  REPOS=("${selected_repos[@]}")
fi

if [ "$LIST_ONLY" = true ]; then
  printf '%s\n' "${REPOS[@]}"
  exit 0
fi

# Default target is the parent of .github/scripts/ -> i.e. the org workspace root.
if [ -z "$TARGET_DIR" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  TARGET_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
fi

mkdir -p "$TARGET_DIR"

# Drop any GIT_CONFIG_* configuration inherited from the caller. "public" must
# mean public: a stale rewrite from an earlier step must not silently
# authenticate (or mis-authenticate) these clones.
clear_inherited_git_config() {
  local count="${GIT_CONFIG_COUNT:-0}" index=0
  case "$count" in
    ''|*[!0-9]*) count=0 ;;
  esac
  while [ "$index" -lt "$count" ]; do
    unset "GIT_CONFIG_KEY_${index}" "GIT_CONFIG_VALUE_${index}" || true
    index=$((index + 1))
  done
  unset GIT_CONFIG_COUNT || true
}

configure_git_auth() {
  clear_inherited_git_config

  local token=""
  if [ "$AUTH_MODE" != "public" ]; then
    # Indirect expansion: read whichever variable --token-env named.
    token="${!TOKEN_ENV-}"
    if [ -z "$token" ]; then
      if [ "$AUTH_MODE" = "token" ]; then
        echo "error: --auth token requires a non-empty \$$TOKEN_ENV." >&2
        echo "       Plain 'git clone' ignores \$GH_TOKEN, and the repository-scoped" >&2
        echo "       GITHUB_TOKEN cannot read other organization repositories." >&2
        echo "       Provide an org-scoped token, or use --auth public for public repos." >&2
        exit 1
      fi
      AUTH_MODE="public"
    fi
  fi

  if [ "$AUTH_MODE" != "public" ] && [ "$PROTOCOL" = "ssh" ]; then
    echo "error: --auth $AUTH_MODE applies to HTTPS clones; --ssh uses SSH keys" >&2
    exit 2
  fi

  # Neutralise any credential helper configured on the machine so an ambient
  # credential cannot turn an intended anonymous clone into an authenticated
  # one (or vice versa), and never block on an interactive prompt.
  export GIT_TERMINAL_PROMPT=0
  export GIT_CONFIG_KEY_0="credential.helper"
  export GIT_CONFIG_VALUE_0=""

  if [ "$AUTH_MODE" = "public" ]; then
    export GIT_CONFIG_COUNT=1
    AUTH_DESCRIPTION="public (no credentials)"
  else
    # Process-scoped only: git passes GIT_CONFIG_* to child processes but
    # never persists them, so the token cannot survive into a later CI step.
    export GIT_CONFIG_COUNT=2
    export GIT_CONFIG_KEY_1="url.https://x-access-token:${token}@github.com/.insteadOf"
    export GIT_CONFIG_VALUE_1="https://github.com/"
    AUTH_DESCRIPTION="token from \$$TOKEN_ENV (process-scoped)"
  fi
  export AUTH_DESCRIPTION
}

configure_git_auth

repo_url() {
  local repo="$1"
  if [ "$PROTOCOL" = "ssh" ]; then
    echo "git@github.com:${ORG}/${repo}.git"
  else
    echo "https://github.com/${ORG}/${repo}.git"
  fi
}

clone_or_update() {
  local repo="$1"
  local dest="${TARGET_DIR}/${repo}"
  local url output
  url="$(repo_url "$repo")"

  if [ -d "$dest/.git" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "[dry-run] update: $dest"
      return 0
    fi
    if output="$(git -C "$dest" fetch --quiet --prune origin 2>&1)"; then
      printf "  updated  %s\n" "$repo"
    else
      # Surface git's own diagnostic. Swallowing it turns an authentication
      # or visibility problem into an unexplained "FAILED".
      printf "  FAILED   %s (fetch): %s\n" "$repo" "${output:-no output}" >&2
      return 1
    fi
  else
    if [ "$DRY_RUN" = true ]; then
      echo "[dry-run] clone:  $url -> $dest"
      return 0
    fi
    if output="$(git clone --quiet "$url" "$dest" 2>&1)"; then
      printf "  cloned   %s\n" "$repo"
    else
      printf "  FAILED   %s (clone): %s\n" "$repo" "${output:-no output}" >&2
      if [ "$AUTH_MODE" = "public" ]; then
        printf "           (cloned anonymously; if %s is private, rerun with --auth token)\n" \
          "$repo" >&2
      fi
      return 1
    fi
  fi
}

export -f clone_or_update repo_url
export TARGET_DIR PROTOCOL ORG DRY_RUN AUTH_MODE

echo "Target directory: $TARGET_DIR"
echo "Protocol:         $PROTOCOL"
echo "Authentication:   $AUTH_DESCRIPTION"
echo "Repositories:     ${#REPOS[@]}"
echo "Parallelism:      $JOBS"
echo ""

# Use xargs -P for portable parallelism (works on macOS + Linux).
# Track failures via a temp file (mapfile/wait approach is harder cross-platform).
FAIL_FILE="$(mktemp)"
trap 'rm -f "$FAIL_FILE"' EXIT
export FAIL_FILE

printf "%s\n" "${REPOS[@]}" \
  | xargs -P "$JOBS" -I{} bash -c 'clone_or_update "$@" || echo "{}" >> "$FAIL_FILE"' _ {}

if [ -s "$FAIL_FILE" ]; then
  echo ""
  echo "✗ Some repositories failed:" >&2
  sort -u "$FAIL_FILE" | sed 's/^/    /' >&2
  exit 1
fi

echo ""
echo "✓ All ${#REPOS[@]} repositories ready in $TARGET_DIR"
