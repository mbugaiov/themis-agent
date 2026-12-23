#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FILE="${1:-review.md}"
RULE_EVAL_EXIT_FILE="${RULE_EVAL_EXIT_FILE:-rule-eval-pr.exit}"
if [[ -f "$RULE_EVAL_EXIT_FILE" ]] && [[ "$(cat "$RULE_EVAL_EXIT_FILE")" != "0" ]]; then
  echo "Review gate FAILED — rule-eval PR gate failed (see rule-eval-pr.exit)" >&2
  exit 1
fi
exec python3 "$ROOT/scripts/review_gate.py" "$FILE"
