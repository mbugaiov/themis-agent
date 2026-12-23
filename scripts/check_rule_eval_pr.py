#!/usr/bin/env python3
"""CI gate: review-rules/ PRs must pass rule-eval + case immutability."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from rule_eval_lib import compare_eval, list_cases, lock_violations, review_rule_stems_from_diff  # noqa: E402


def _git_lines(*args: str) -> list[str]:
    out = subprocess.check_output(["git", *args], cwd=_ROOT, text=True)
    return [ln for ln in out.splitlines() if ln.strip()]


def main() -> int:
    base = os.environ.get("BASE_REF", "origin/main")
    changed = _git_lines("diff", "--name-only", f"{base}...HEAD")
    if not any(p.startswith("review-rules/") for p in changed):
        print("RULE_EVAL_PR_SKIP no review-rules changes")
        return 0

    rule_eval_root = _ROOT / "tests" / "rule-eval"
    lock_path = rule_eval_root / "cases.lock.json"
    if not lock_path.is_file():
        print(f"check_rule_eval_pr: missing {lock_path}", file=sys.stderr)
        return 2
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    violations = lock_violations(changed, lock, rule_eval_root)
    if violations:
        for v in violations:
            print(v, file=sys.stderr)
        return 2

    baseline_path = rule_eval_root / "fixtures" / "baseline-eval.json"
    if not baseline_path.is_file():
        print(f"check_rule_eval_pr: missing {baseline_path}", file=sys.stderr)
        return 2

    fd, cand_name = tempfile.mkstemp(suffix=".json", prefix="rule-eval-cand-")
    os.close(fd)
    candidate_path = Path(cand_name)
    try:
        if not os.environ.get("CURSOR_API_KEY"):
            # eval_rules.sh writes not_evaluated and exits 2
            ec = subprocess.call(["bash", "scripts/eval_rules.sh", str(candidate_path)], cwd=_ROOT)
            if ec == 2:
                print("RULE_EVAL_PR_FAIL not evaluated (CURSOR_API_KEY unset)", file=sys.stderr)
                return 1
            return ec

        ec = subprocess.call(["bash", "scripts/eval_rules.sh", str(candidate_path)], cwd=_ROOT)
        if ec != 0:
            return ec

        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
        diff_text = subprocess.check_output(
            ["git", "diff", f"{base}...HEAD", "--", "review-rules/"],
            cwd=_ROOT,
            text=True,
        )
        new_stems = review_rule_stems_from_diff(diff_text)
        catalog = list_cases(rule_eval_root)
        ok, errs = compare_eval(
            baseline, candidate, new_rule_stems=new_stems, case_catalog=catalog
        )
        if not ok:
            for e in errs:
                print("RULE_EVAL_PR_FAIL", e, file=sys.stderr)
            return 1
        for cid, c in (candidate.get("cases") or {}).items():
            if not c.get("ok", True):
                print(f"RULE_EVAL_PR_FAIL case {cid} expectation mismatch", file=sys.stderr)
                return 1
        print("RULE_EVAL_PR_OK")
        return 0
    finally:
        candidate_path.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())