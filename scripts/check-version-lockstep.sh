#!/usr/bin/env bash
# Verify that every Streamline repository declares the same version number.
# Exit 1 for drift or a missing authority; exit 2 for usage/source errors.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/version-contract.py" check "$@"
