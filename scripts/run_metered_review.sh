#!/usr/bin/env bash
# Run a Themis review or isolation prompt and keep the token meter.
# Usage:
#   bash scripts/run_metered_review.sh \
#     --prompt-file FILE --text-out review.md --usage-out usage.json \
#     [--stream-out review.stream.jsonl] [--err-out review.err] \
#     [--seat review] [--agent Themis] [--slug SLUG] [--ticket N]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROMPT_FILE=""
TEXT_OUT=""
USAGE_OUT=""
STREAM_OUT=""
ERR_OUT=""
SEAT="review"
AGENT="Themis"
SLUG=""
TICKET=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prompt-file) PROMPT_FILE="${2:-}"; shift 2 ;;
    --text-out) TEXT_OUT="${2:-}"; shift 2 ;;
    --usage-out) USAGE_OUT="${2:-}"; shift 2 ;;
    --stream-out) STREAM_OUT="${2:-}"; shift 2 ;;
    --err-out) ERR_OUT="${2:-}"; shift 2 ;;
    --seat) SEAT="${2:-}"; shift 2 ;;
    --agent) AGENT="${2:-}"; shift 2 ;;
    --slug) SLUG="${2:-}"; shift 2 ;;
    --ticket) TICKET="${2:-}"; shift 2 ;;
    -h|--help)
      echo "Usage: run_metered_review.sh --prompt-file FILE --text-out FILE --usage-out FILE"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$PROMPT_FILE" || -z "$TEXT_OUT" || -z "$USAGE_OUT" ]]; then
  echo "run_metered_review.sh: --prompt-file, --text-out, and --usage-out are required" >&2
  exit 1
fi

REVIEW_BIN="agent"
command -v agent >/dev/null 2>&1 || REVIEW_BIN="cursor-agent"
if [[ -n "${THEMIS_REVIEW_BIN:-}" ]]; then
  REVIEW_BIN="$THEMIS_REVIEW_BIN"
fi

STREAM_TMP="$(mktemp)"
ERR_TMP="$(mktemp)"
cleanup() { rm -f "$STREAM_TMP" "$ERR_TMP"; }
trap cleanup EXIT

set +e
# Pin composer-2.5 only — no fast fallback (cost). Optimize For disabled for team.
"$REVIEW_BIN" --force --api-key "${CURSOR_API_KEY:-}" --model composer-2.5 \
  --output-format stream-json -p "$(cat "$PROMPT_FILE")" > "$STREAM_TMP" 2> "$ERR_TMP"
AGENT_EC=$?
set -e

if [[ -n "$STREAM_OUT" ]]; then
  cp "$STREAM_TMP" "$STREAM_OUT"
fi
if [[ -n "$ERR_OUT" ]]; then
  cp "$ERR_TMP" "$ERR_OUT"
elif [[ -s "$ERR_TMP" ]]; then
  cat "$ERR_TMP" >&2
fi

python3 "$ROOT/scripts/record_usage.py" \
  --seat "$SEAT" --agent "$AGENT" --slug "$SLUG" --ticket "$TICKET" \
  --model composer-2.5 --stream "$STREAM_TMP" --out "$USAGE_OUT" --text-out "$TEXT_OUT"

if [[ ! -s "$TEXT_OUT" ]]; then
  echo "Cursor review produced no output (see build log above)." > "$TEXT_OUT"
fi

# Live rule-eval when this PR touches review-rules/ (review job has CURSOR_API_KEY).
# Nested rule-eval model calls must not re-enter (eval_rules_run.py sets RULE_EVAL_INNER=1).
if [[ -n "${BASE:-}" ]]; then
  BASE_REF="origin/${BASE}"
else
  BASE_REF="${BASE_REF:-origin/main}"
fi
if [[ "${SEAT:-}" != "rule-eval" && "${RULE_EVAL_INNER:-}" != "1" ]] \
  && [[ -n "${CURSOR_API_KEY:-}" ]] \
  && git rev-parse --verify "$BASE_REF" >/dev/null 2>&1; then
  if git diff --name-only "$BASE_REF"...HEAD 2>/dev/null | grep -q '^review-rules/'; then
    RULE_EVAL_EXIT_FILE="${RULE_EVAL_EXIT_FILE:-rule-eval-pr.exit}"
    if BASE_REF="$BASE_REF" bash "$ROOT/scripts/check_rule_eval_pr.sh"; then
      echo 0 >"$RULE_EVAL_EXIT_FILE"
    else
      echo 1 >"$RULE_EVAL_EXIT_FILE"
      AGENT_EC=1
    fi
  fi
fi

exit "$AGENT_EC"
