#!/usr/bin/env bash
# Static rule-eval checks when CURSOR_API_KEY is unavailable (lock + fixtures).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
BASE_REF="${BASE_REF:-origin/main}"
if ! git rev-parse --verify "$BASE_REF" >/dev/null 2>&1; then
  echo "RULE_EVAL_STATIC_SKIP no base ref"
  exit 0
fi
CHANGED="$(git diff --name-only "$BASE_REF"...HEAD || true)"
if ! printf '%s\n' "$CHANGED" | grep -q '^review-rules/'; then
  echo "RULE_EVAL_STATIC_SKIP no review-rules diff"
  exit 0
fi
python3 - "$CHANGED" <<'PY'
import json, subprocess, sys
from pathlib import Path

sys.path.insert(0, "scripts")
from rule_eval_lib import lock_violations

changed = [ln for ln in sys.argv[1].splitlines() if ln.strip()]
base = __import__("os").environ.get("BASE_REF", "origin/main")
lock = json.loads(Path("tests/rule-eval/cases.lock.json").read_text(encoding="utf-8"))
violations = lock_violations(changed, lock, Path("tests/rule-eval"))
if violations:
    for v in violations:
        print(v, file=sys.stderr)
    raise SystemExit(2)
# Live model eval must run in a job with CURSOR_API_KEY (see check_review_gate.sh).
print("RULE_EVAL_STATIC_OK (live eval requires CURSOR_API_KEY in review gate job)")
PY