#!/usr/bin/env bash
# Wrapper for prove_test_without_fix.py
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "$ROOT/scripts/prove_test_without_fix.py" --repo "$ROOT" "$@"