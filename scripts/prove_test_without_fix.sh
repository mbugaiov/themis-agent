#!/usr/bin/env bash
# Wrapper: run prove_test_without_fix.py against the caller's git root (product PR checkout).
set -euo pipefail
SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(git -C "${PWD}" rev-parse --show-toplevel 2>/dev/null || pwd)"
exec python3 "$SCRIPT_ROOT/scripts/prove_test_without_fix.py" --repo "$REPO_ROOT" "$@"
