#!/usr/bin/env bash
# SDK Feature Parity Checker
#
# Reads .github/parity.yml and verifies that each SDK actually implements its
# `required` features by grepping its repository for known marker symbols.
# Marker symbols live in .github/parity-markers.txt — one per feature/SDK pair
# in the form `<feature>:<sdk>=<extended-grep-pattern>`. If a marker is missing
# the feature is treated as "unknown" rather than "missing" and reported.
#
# Usage:
#   .github/scripts/check-sdk-parity.sh                # check all
#   .github/scripts/check-sdk-parity.sh --sdk go       # one SDK
#   .github/scripts/check-sdk-parity.sh --strict       # fail on `should`-level gaps too
#   .github/scripts/check-sdk-parity.sh --json
#   .github/scripts/check-sdk-parity.sh --list-repos   # repos this run reads
#
# Exit:
#   0 = all required features satisfied (and `should` if --strict)
#   1 = at least one required feature is missing
#   2 = usage / IO error

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "$SCRIPT_DIR/../.." && pwd)"
PARITY_FILE="$SCRIPT_DIR/../parity.yml"
MARKERS_FILE="$SCRIPT_DIR/../parity-markers.txt"

ONLY_SDK=""
STRICT=false
JSON=false
LIST_REPOS=false

while [ $# -gt 0 ]; do
  case "$1" in
    --sdk)    ONLY_SDK="${2:?--sdk requires a name}"; shift ;;
    --strict) STRICT=true ;;
    --json)   JSON=true ;;
    --list-repos) LIST_REPOS=true ;;
    -h|--help) sed -n '2,18p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -f "$PARITY_FILE" ]  || { echo "error: missing $PARITY_FILE" >&2; exit 2; }

# Parse parity.yml without yq dependency. We only support the structure documented
# at the top of parity.yml.
python3 - "$PARITY_FILE" "$MARKERS_FILE" "$WORKSPACE" "$ONLY_SDK" "$STRICT" "$JSON" "$LIST_REPOS" <<'PY'
import os, re, subprocess, sys, json

parity_file, markers_file, workspace, only_sdk, strict_str, json_str, list_repos_str = sys.argv[1:8]
strict = strict_str == "true"
emit_json = json_str == "true"
list_repos = list_repos_str == "true"

# --- Tiny YAML loader (limited subset) ----------------------------------------
def load_yaml(path):
    try:
        import yaml  # type: ignore
        with open(path) as f:
            return yaml.safe_load(f)
    except ImportError:
        pass
    # Fallback: write a parser specific to our schema (sdks: + features:).
    # This avoids requiring PyYAML in CI.
    with open(path) as f:
        text = f.read()
    data = {"sdks": {}, "features": {}}
    section = None
    current_feature = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if line.startswith("version:"):
            continue
        if line.startswith("sdks:"):
            section = "sdks"; continue
        if line.startswith("features:"):
            section = "features"; current_feature = None; continue
        if section == "sdks" and re.match(r"^  [\w_-]+:", line):
            m = re.match(r"^  ([\w_-]+):\s*\{(.*)\}\s*$", line)
            if not m:
                continue
            name = m.group(1)
            attrs = {}
            for kv in re.findall(r"(\w+)\s*:\s*([^,}]+)", m.group(2)):
                attrs[kv[0]] = kv[1].strip()
            data["sdks"][name] = attrs
        elif section == "features":
            m = re.match(r"^  ([\w_]+):\s*$", line)
            if m:
                current_feature = m.group(1)
                data["features"][current_feature] = {"description": "", "status": {}}
                continue
            if current_feature is None:
                continue
            m = re.match(r"^    description:\s*(.*)$", line)
            if m:
                data["features"][current_feature]["description"] = m.group(1).strip()
                continue
            m = re.match(r"^    status:\s*\{(.*)\}\s*$", line)
            if m:
                for kv in re.findall(r"(\w+)\s*:\s*([\w_]+)", m.group(1)):
                    data["features"][current_feature]["status"][kv[0]] = kv[1]
    return data

cfg = load_yaml(parity_file)
sdks = cfg.get("sdks", {})
features = cfg.get("features", {})

# --- Repository selection ------------------------------------------------------
# Emitting the repositories this run actually reads lets the CI job clone only
# those, instead of the whole organization. Fewer clones means fewer chances of
# needing credentials for a repository the parity check never opens.
if list_repos:
    if only_sdk and only_sdk not in sdks:
        print(f"error: unknown sdk '{only_sdk}'", file=sys.stderr)
        sys.exit(2)
    target = [only_sdk] if only_sdk else list(sdks.keys())
    names = []
    for sdk in target:
        repo = sdks.get(sdk, {}).get("repo", "")
        if not repo:
            print(f"error: sdk '{sdk}' declares no repo in {parity_file}", file=sys.stderr)
            sys.exit(2)
        if repo not in names:
            names.append(repo)
    if not names:
        print(f"error: {parity_file} declares no SDK repositories", file=sys.stderr)
        sys.exit(2)
    print("\n".join(names))
    sys.exit(0)

# --- Markers ------------------------------------------------------------------
markers = {}
if os.path.exists(markers_file):
    with open(markers_file) as f:
        for raw in f:
            line = raw.split("#", 1)[0].rstrip()
            if not line.strip():
                continue
            m = re.match(r"^([\w_]+):([\w_]+)\s*=\s*(.+)$", line)
            if m:
                markers[(m.group(1), m.group(2))] = m.group(3)

def repo_path(sdk_name):
    info = sdks.get(sdk_name, {})
    repo = info.get("repo", "")
    return os.path.join(workspace, repo)

def has_marker(sdk_name, feature):
    pattern = markers.get((feature, sdk_name))
    if pattern is None:
        return None  # unknown
    repo = repo_path(sdk_name)
    if not os.path.isdir(repo):
        return None
    try:
        res = subprocess.run(
            ["grep", "-RIlE", "--include=*.go", "--include=*.py", "--include=*.ts",
             "--include=*.tsx", "--include=*.js", "--include=*.java", "--include=*.kt",
             "--include=*.swift", "--include=*.rs", "--include=*.cs",
             "--exclude-dir=node_modules", "--exclude-dir=target", "--exclude-dir=dist",
             "--exclude-dir=build", "--exclude-dir=.git",
             pattern, repo],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return res.returncode == 0
    except FileNotFoundError:
        return None

# --- Evaluate -----------------------------------------------------------------
results = []
fail_required = 0
fail_should = 0
unknown = 0

target_sdks = [only_sdk] if only_sdk else list(sdks.keys())
for sdk in target_sdks:
    if sdk not in sdks:
        print(f"error: unknown sdk '{sdk}'", file=sys.stderr); sys.exit(2)
    for fname, fdata in features.items():
        level = fdata.get("status", {}).get(sdk, "should")
        if level == "na":
            results.append({"sdk": sdk, "feature": fname, "level": level, "result": "n/a"})
            continue
        present = has_marker(sdk, fname)
        if present is True:
            res = "ok"
        elif present is False:
            res = "missing"
            if level == "required":
                fail_required += 1
            elif level == "should":
                fail_should += 1
        else:
            res = "unknown"
            unknown += 1
        results.append({"sdk": sdk, "feature": fname, "level": level, "result": res})

if emit_json:
    print(json.dumps({
        "summary": {
            "required_missing": fail_required,
            "should_missing": fail_should,
            "unknown": unknown,
            "total": len(results),
        },
        "items": results,
    }, indent=2))
else:
    print(f"{'SDK':<10} {'FEATURE':<22} {'LEVEL':<10} RESULT")
    print(f"{'-'*10} {'-'*22} {'-'*10} {'-'*8}")
    for r in results:
        marker = {"ok":"✓","missing":"✗","unknown":"?","n/a":"-"}[r["result"]]
        print(f"{r['sdk']:<10} {r['feature']:<22} {r['level']:<10} {marker} {r['result']}")
    print()
    print(f"required missing: {fail_required}")
    print(f"should   missing: {fail_should}")
    print(f"unknown (no marker): {unknown}")

exit_code = 0
if fail_required > 0:
    exit_code = 1
if strict and fail_should > 0:
    exit_code = 1
sys.exit(exit_code)
PY
