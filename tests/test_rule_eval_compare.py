#!/usr/bin/env python3
"""Unit tests for rule-eval comparison (recorded outputs, no model calls)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from rule_eval_lib import (  # noqa: E402
    build_cases_lock,
    case_eval_ok,
    compare_eval,
    list_cases,
    lock_violations,
    majority_blocked,
    review_rule_stems_from_diff,
    verdicts_from_texts,
)
from review_gate import review_has_blockers  # noqa: E402


FIXTURES = Path(__file__).parent / "rule-eval" / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class RuleEvalCompareTests(unittest.TestCase):
    def test_majority_vote(self) -> None:
        self.assertTrue(majority_blocked([True, True, False]))
        self.assertFalse(majority_blocked([True, False, False]))
        self.assertTrue(majority_blocked([True, False, True]))

    def test_case_eval_ok_rejects_run_errors(self) -> None:
        # Two fake "blocked" errors + one LGTM must not pass a bad case.
        self.assertFalse(
            case_eval_ok(True, [True, True, False], [True, True, False]),
        )
        self.assertTrue(case_eval_ok(True, [True, True, False], [False, False, False]))
        # Empty runs marked as errors must fail even if majority_blocked would match.
        self.assertFalse(case_eval_ok(True, [True, True, True], [True, False, False]))

    def test_review_has_blockers_empty_spellings(self) -> None:
        empty = "## Summary\nx\n\n## Blocking issues\n(None.)\n"
        self.assertFalse(review_has_blockers(empty))
        self.assertFalse(review_has_blockers("## Blocking issues\n(None)\n"))
        self.assertFalse(review_has_blockers("## Blocking issues\n(none).\n"))
        self.assertFalse(review_has_blockers("## Blocking issues\n(none)\n"))
        self.assertFalse(review_has_blockers("## Blocking issues\nNone.\n"))
        blocked = "## Blocking issues\n1. Real issue\n"
        self.assertTrue(review_has_blockers(blocked))

    def test_verdicts_from_recorded_texts(self) -> None:
        lgtm = "LGTM - no blocking issues found."
        blocked = "## Summary\nx\n\n## Blocking issues\n1. Missing tests\n"
        vs = verdicts_from_texts([lgtm, blocked, lgtm])
        self.assertEqual(vs, [False, True, False])

    def test_compare_regression_and_false_block(self) -> None:
        baseline = _load("baseline-eval.json")
        candidate_ok = _load("candidate-ok.json")
        ok, errs = compare_eval(baseline, candidate_ok, case_catalog=list_cases(FIXTURES.parent))
        self.assertTrue(ok, errs)

        candidate_regress = _load("candidate-regression.json")
        ok2, errs2 = compare_eval(baseline, candidate_regress, case_catalog=list_cases(FIXTURES.parent))
        self.assertFalse(ok2)
        self.assertTrue(any("regression" in e for e in errs2))

        candidate_false = _load("candidate-false-block.json")
        ok3, errs3 = compare_eval(baseline, candidate_false, case_catalog=list_cases(FIXTURES.parent))
        self.assertFalse(ok3)
        self.assertTrue(any("false block" in e for e in errs3))

    def test_new_rule_requires_bad_case(self) -> None:
        baseline = _load("baseline-eval.json")
        candidate = _load("candidate-ok.json")
        catalog = list_cases(FIXTURES.parent)
        ok, errs = compare_eval(
            baseline,
            candidate,
            new_rule_stems={"99-new-rule"},
            case_catalog=catalog,
        )
        self.assertFalse(ok)
        self.assertTrue(any("99-new-rule" in e for e in errs))

    def test_review_rule_stems_from_diff(self) -> None:
        diff = "diff --git a/review-rules/99-demo.md b/review-rules/99-demo.md\n+++ b/review-rules/99-demo.md\n"
        stems = review_rule_stems_from_diff(diff)
        self.assertIn("99-demo", stems)

    def test_cases_lock_matches_tree(self) -> None:
        rule_eval = FIXTURES.parent
        lock_path = rule_eval / "cases.lock.json"
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        built = build_cases_lock(rule_eval)
        for k, h in lock.items():
            if k == "cases.lock.json":
                continue
            self.assertEqual(built.get(k), h, f"lock drift on {k}")

    def test_lock_violations_immutability(self) -> None:
        rule_eval = FIXTURES.parent
        lock = json.loads((rule_eval / "cases.lock.json").read_text(encoding="utf-8"))
        locked_rel = next(k for k in lock if k.startswith("bad/") and k.endswith("diff.txt"))
        locked_path = f"tests/rule-eval/{locked_rel}"
        v = lock_violations([locked_path], lock, rule_eval)
        self.assertEqual(v, [f"immutable case changed: {locked_path}"])
        allowed = lock_violations(
            ["tests/rule-eval/README.md", "tests/rule-eval/fixtures/baseline-eval.json"],
            lock,
            rule_eval,
        )
        self.assertEqual(allowed, [])


if __name__ == "__main__":
  unittest.main()