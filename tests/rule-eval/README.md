# Rule eval (synthetic diffs)

Synthetic `good/` and `bad/` cases exercise shared `review-rules/` without product code.

- `scripts/eval_rules.sh` runs each case **3 times**; majority blocked counts.
- Without `CURSOR_API_KEY`, status is `not_evaluated` and gates **fail** (never pass).
- `scripts/check_rule_eval_pr.py` runs on PRs that touch `review-rules/`.
- Case files are locked in `cases.lock.json` — do not edit cases in the same PR as rule changes.