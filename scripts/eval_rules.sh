#!/usr/bin/env bash
# Evaluate review-rules against synthetic good/bad cases (majority of 3 model runs).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
OUT_JSON="${1:-}"

if [[ -z "$OUT_JSON" ]]; then
  echo "Usage: eval_rules.sh <out.json>   # exits 0 pass, 1 fail, 2 not evaluated" >&2
  exit 2
fi

if [[ -z "${CURSOR_API_KEY:-}" ]]; then
  python3 - "$OUT_JSON" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from rule_eval_lib import build_result_payload
payload = build_result_payload(status="not_evaluated", cases={}, reason="CURSOR_API_KEY unset")
Path(sys.argv[1]).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print("RULE_EVAL_NOT_EVALUATED reason=CURSOR_API_KEY unset", file=sys.stderr)
PY
  exit 2
fi

chmod +x scripts/build_rule_eval_prompt.sh scripts/run_metered_review.sh
exec python3 scripts/eval_rules_run.py "$OUT_JSON" "${@:2}"