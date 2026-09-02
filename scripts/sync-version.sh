#!/usr/bin/env bash
# Reproducibly update every current version surface in the shared contract.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/version-contract.py" sync "$@"
