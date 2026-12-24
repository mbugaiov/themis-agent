#!/usr/bin/env bash
# Build a synthetic PR review prompt for rule-eval cases (no live GitHub PR).
set -euo pipefail

SCRIPT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
THEMIS_ROOT="$SCRIPT_ROOT"
CASE_DIR=""
RULES_OVERRIDE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --case-dir) CASE_DIR="${2:-}"; shift 2 ;;
    --themis-root) THEMIS_ROOT="${2:-}"; shift 2 ;;
    --rules-override) RULES_OVERRIDE="${2:-}"; shift 2 ;;
    -h|--help)
      echo "Usage: build_rule_eval_prompt.sh --case-dir tests/rule-eval/bad/foo [--themis-root .] [--rules-override DIR]"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$CASE_DIR" || ! -d "$CASE_DIR" ]]; then
  echo "build_rule_eval_prompt: --case-dir required" >&2
  exit 2
fi
if [[ ! -f "$CASE_DIR/diff.txt" ]]; then
  echo "build_rule_eval_prompt: missing diff.txt in $CASE_DIR" >&2
  exit 2
fi

RULES_DIR="$THEMIS_ROOT/review-rules"
if [[ -n "$RULES_OVERRIDE" ]]; then
  RULES_DIR="$RULES_OVERRIDE"
fi
if [[ ! -d "$RULES_DIR" ]]; then
  echo "build_rule_eval_prompt: missing review-rules at $RULES_DIR" >&2
  exit 2
fi

META_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$CASE_DIR/case.json" 2>/dev/null || basename "$CASE_DIR")"
PR_BODY=""
[[ -f "$CASE_DIR/pr_body.txt" ]] && PR_BODY="$(cat "$CASE_DIR/pr_body.txt")"

cat <<EOF
You are Themis, reviewing a **synthetic** pull request for rule-eval case \`${META_ID}\`.
There is no real GitHub PR — judge only the diff and description below against the shared rules.

## Authority
Shared Themis rules inlined below (from themis-agent/review-rules/). Apply them strictly.

## Synthetic PR description
${PR_BODY:-_(none provided)_}

## Synthetic diff (apply mentally as origin/main...HEAD)
\`\`\`diff
$(cat "$CASE_DIR/diff.txt")
\`\`\`

## Required output format
Follow review-rules/20-review-output.md (inlined below) for section headers and empty-blocking aliases.
When there are no blocking issues, write \`None.\` (or another documented empty-blocking alias) under \`## Blocking issues\`, or use the single-line \`LGTM - no blocking issues found.\` verdict — never leave the Blocking section blank.

EOF

RULE_FILES=()
while IFS= read -r f; do
  RULE_FILES+=("$f")
done < <(find "$RULES_DIR" -maxdepth 1 -type f -name '[0-9]*.md' | LC_ALL=C sort)

for f in "${RULE_FILES[@]}"; do
  echo ""
  echo "---"
  echo "### Shared rule: $(basename "$f")"
  cat "$f"
done