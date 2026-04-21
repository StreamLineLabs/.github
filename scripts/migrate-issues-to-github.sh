#!/usr/bin/env bash
# Migrate the markdown issue files in streamline/issues/*.md into real GitHub
# Issues in the streamlinelabs/streamline repository, then optionally archive
# the directory.
#
# Each filename is parsed as `<order>-<slug>.md`. The first H1 line of the file
# becomes the issue title; the rest of the file becomes the body. A footer is
# appended pointing back to the original markdown commit for traceability.
#
# Labels:
#   - migrated-from-md
#   - the slug-leading numeric prefix becomes a `seq:NN` label
#
# Usage:
#   .github/scripts/migrate-issues-to-github.sh                 # dry-run
#   .github/scripts/migrate-issues-to-github.sh --apply         # actually create
#   .github/scripts/migrate-issues-to-github.sh --apply --archive
#       # also `git mv` the markdown files into streamline/issues/_archived/
#
# Requirements:
#   - gh CLI authenticated (`gh auth status`)
#   - run from anywhere; resolves paths via this script's location

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$SCRIPT_DIR/../.." && pwd)"
ISSUES_DIR="$WORKSPACE/streamline/issues"
REPO="streamlinelabs/streamline"

APPLY=false
ARCHIVE=false
LIMIT=0   # 0 = no limit

while [ $# -gt 0 ]; do
  case "$1" in
    --apply)   APPLY=true ;;
    --archive) ARCHIVE=true ;;
    --repo)    REPO="${2:?--repo requires owner/name}"; shift ;;
    --limit)   LIMIT="${2:?--limit requires N}"; shift ;;
    -h|--help) sed -n '2,21p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -d "$ISSUES_DIR" ] || { echo "error: $ISSUES_DIR not found" >&2; exit 2; }

if [ "$APPLY" = true ]; then
  command -v gh >/dev/null || { echo "error: gh CLI not installed" >&2; exit 2; }
  gh auth status >/dev/null 2>&1 || { echo "error: run 'gh auth login' first" >&2; exit 2; }
fi

echo "Source dir: $ISSUES_DIR"
echo "Repo:       $REPO"
echo "Mode:       $([ "$APPLY" = true ] && echo APPLY || echo DRY-RUN)"
echo ""

count=0
created=0
skipped=0

# Sort numerically by leading digits so issues are created in roadmap order.
FILES=()
while IFS= read -r line; do FILES+=("$line"); done < <(ls "$ISSUES_DIR"/*.md 2>/dev/null | sort -V)

for file in "${FILES[@]}"; do
  count=$((count + 1))
  base="$(basename "$file" .md)"
  seq="$(echo "$base" | sed -E 's/^([0-9]+).*/\1/')"
  slug="$(echo "$base" | sed -E 's/^[0-9]+-//')"

  # Title = first heading; fallback to slug.
  title="$(grep -m1 -E '^# ' "$file" | sed -E 's/^# +//' || true)"
  [ -z "$title" ] && title="$(echo "$slug" | tr '-' ' ')"

  # Body = file minus the first H1 line.
  body_file="$(mktemp)"
  awk 'BEGIN{drop=1} /^# / && drop{drop=0; next} {print}' "$file" > "$body_file"
  printf '\n\n---\n_Migrated from `streamline/issues/%s` by `migrate-issues-to-github.sh` on %s._\n' \
    "$(basename "$file")" "$(date -u +%Y-%m-%d)" >> "$body_file"

  labels="migrated-from-md,seq:$seq"
  # Domain-derived label (best-effort) from the slug.
  case "$slug" in
    *cluster*|*replication*) labels="$labels,area:clustering" ;;
    *auth*|*sasl*|*acl*|*tls*) labels="$labels,area:security" ;;
    *cdc*) labels="$labels,area:cdc" ;;
    *wasm*) labels="$labels,area:wasm" ;;
    *cloud*|*tier*) labels="$labels,area:cloud" ;;
    *bench*|*perf*) labels="$labels,area:performance" ;;
    *docs*|*onboarding*|*dx*) labels="$labels,area:dx" ;;
    *quality*|*refactor*) labels="$labels,area:tech-debt" ;;
  esac

  if [ "$APPLY" = false ]; then
    printf '  [DRY] %-12s  %s\n' "seq:$seq" "$title"
    rm -f "$body_file"
  else
    if existing="$(gh issue list --repo "$REPO" --search "$title in:title" \
                     --json number,title --jq '.[] | select(.title=="'"$title"'") | .number' \
                     2>/dev/null)" && [ -n "$existing" ]; then
      printf '  [SKIP] #%s already exists: %s\n' "$existing" "$title"
      skipped=$((skipped + 1))
      rm -f "$body_file"
    else
      url="$(gh issue create --repo "$REPO" \
              --title "$title" --body-file "$body_file" --label "$labels" 2>&1)" || {
        echo "  [FAIL] $title :: $url" >&2
        rm -f "$body_file"
        continue
      }
      printf '  [NEW]  %s -> %s\n' "$title" "$url"
      created=$((created + 1))
      rm -f "$body_file"
    fi
  fi

  if [ "$LIMIT" -gt 0 ] && [ $count -ge "$LIMIT" ]; then break; fi
done

echo ""
echo "Processed: $count | Created: $created | Skipped: $skipped"

if [ "$APPLY" = true ] && [ "$ARCHIVE" = true ]; then
  archive="$ISSUES_DIR/_archived"
  mkdir -p "$archive"
  for file in "${FILES[@]}"; do
    if [ -f "$file" ]; then
      git -C "$WORKSPACE/streamline" mv "issues/$(basename "$file")" "issues/_archived/" 2>/dev/null \
        || mv "$file" "$archive/"
    fi
  done
  echo "Archived $count files into $archive"
fi
