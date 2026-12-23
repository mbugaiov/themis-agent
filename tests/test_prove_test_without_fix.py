#!/usr/bin/env python3
"""Contract tests for prove_test_without_fix (synthetic mini-repos)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from prove_test_without_fix import classify_changes, is_test_path, prove, verdict_from_run  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


def _run(label: str) -> dict:
    repo = FIX / label
    return prove(repo, "proof-base", "proof-head", "PYTHONPATH=. python3 tests/test_lib.py", timeout=60)


class ProveMiniRepoTests(unittest.TestCase):
    def test_tests_plus_docs_only_is_not_applicable(self) -> None:
        paths = ["tests/test_foo.py", "README.md", "docs/WIRING.md"]
        has_tests, has_code = classify_changes(paths)
        self.assertTrue(has_tests)
        self.assertFalse(has_code)

    def test_is_test_path_conventions(self) -> None:
        self.assertTrue(is_test_path("pkg/foo_test.py"))
        self.assertTrue(is_test_path("tests/conftest.py"))
        self.assertTrue(is_test_path("__tests__/api.test.js"))

    def test_main_exit_codes(self) -> None:
        script = _ROOT / "scripts/prove_test_without_fix.py"
        cmd_base = ["python3", str(script), "--base", "proof-base", "--head", "proof-head"]

        proc = subprocess.run(
            [*cmd_base, "--test-cmd", "PYTHONPATH=. python3 tests/test_lib.py",
             "--repo", str(FIX / "proven")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("proven", proc.stdout)
        proc_json = subprocess.run(
            [*cmd_base, "--test-cmd", "PYTHONPATH=. python3 tests/test_lib.py",
             "--repo", str(FIX / "proven"), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_json.returncode, 0)
        self.assertEqual(json.loads(proc_json.stdout)["result"], "proven")

        proc = subprocess.run(
            [*cmd_base, "--test-cmd", "PYTHONPATH=. python3 tests/test_lib.py",
             "--repo", str(FIX / "not-proven")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not-proven", proc.stdout)

        proc = subprocess.run(
            [*cmd_base, "--test-cmd", "true", "--repo", str(FIX / "not-applicable")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 3)
        self.assertIn("not-applicable", proc.stdout)

        proc = subprocess.run(
            [*cmd_base, "--test-cmd", "PYTHONPATH=. python3 tests/test_lib.py",
             "--repo", str(FIX / "inconclusive")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("inconclusive", proc.stdout)

    def test_added_file_proven(self) -> None:
        p = _run("added-file")
        self.assertEqual(p["result"], "proven")

    def test_proven(self) -> None:
        p = _run("proven")
        self.assertEqual(p["result"], "proven")

    def test_not_proven(self) -> None:
        p = _run("not-proven")
        self.assertEqual(p["result"], "not-proven")

    def test_inconclusive(self) -> None:
        p = _run("inconclusive")
        self.assertEqual(p["result"], "inconclusive")

    def test_not_applicable(self) -> None:
        p = _run("not-applicable")
        self.assertEqual(p["result"], "not-applicable")

    def test_checkout_unchanged(self) -> None:
        repo = FIX / "proven"
        before = subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True)
        _run("proven")
        after = subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True)
        self.assertEqual(before, after)

    def test_verdict_unmatched_failure_is_inconclusive(self) -> None:
        self.assertEqual(verdict_from_run(1, "error: something unexpected"), "inconclusive")

    def test_verdict_pytest_failed_summary(self) -> None:
        out = "========================= short test summary info =========================\n1 failed in 0.02s\n"
        self.assertEqual(verdict_from_run(1, out), "proven")

    def test_verdict_pytest_assertion_output(self) -> None:
        out = """=========================== test session starts ============================
FAILED tests/test_foo.py::test_bar - AssertionError: assert 0 == 1
========================= short test summary info =========================
"""
        self.assertEqual(verdict_from_run(1, out), "proven")

    def test_shell_wrapper_uses_caller_git_root(self) -> None:
        repo = FIX / "proven"
        out = subprocess.check_output(
            [
                "bash",
                str(_ROOT / "scripts/prove_test_without_fix.sh"),
                "--base",
                "proof-base",
                "--head",
                "proof-head",
                "--test-cmd",
                "PYTHONPATH=. python3 tests/test_lib.py",
                "--json",
            ],
            cwd=str(repo),
            text=True,
        )
        payload = json.loads(out)
        self.assertEqual(payload["result"], "proven")


if __name__ == "__main__":
    unittest.main()
