#!/usr/bin/env python3
"""Prove changed tests fail when production fix is reverted (scratch git clone)."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RESULTS = ("proven", "not-proven", "inconclusive", "not-applicable")


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=str(repo), text=True, stderr=subprocess.STDOUT
    ).strip()


def exists_at_rev(repo: Path, rev: str, path: str) -> bool:
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{rev}:{path}"],
        cwd=repo,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc.returncode == 0


def changed_paths(repo: Path, base: str, head: str) -> list[str]:
    out = _git(repo, "diff", "--name-only", f"{base}...{head}")
    return [ln for ln in out.splitlines() if ln.strip()]


def is_test_path(path: str) -> bool:
    p = path.replace("\\", "/")
    base = p.rsplit("/", 1)[-1]
    if p.startswith("tests/") or "/tests/" in p or "/__tests__/" in p or p.startswith("__tests__/"):
        return True
    if base == "conftest.py" or base.endswith("_test.py"):
        return True
    return bool(re.search(r"(?:^|/)test_[^/]+\.py$", p) or re.search(r"\.test\.[a-z]+$", p))


def is_production_path(path: str) -> bool:
    """Non-test paths that can carry a fix (exclude docs-only metadata)."""
    p = path.replace("\\", "/")
    if is_test_path(p):
        return False
    if p.startswith("docs/") or p.endswith(".md"):
        return False
    return True


def classify_changes(paths: list[str]) -> tuple[bool, bool]:
    tests = [p for p in paths if is_test_path(p)]
    code = [p for p in paths if is_production_path(p)]
    return bool(tests), bool(code)


def run_test_cmd(cmd: str, cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") + (e.stderr or "")
        return 124, out + "\n(timeout)\n"


def verdict_from_run(ec: int, output: str) -> str:
    if ec == 124:
        return "inconclusive"
    low = output.lower()
    if ec != 0:
        if any(
            s in low
            for s in (
                "assertionerror",
                "assertion error",
                "assertionerror:",
                "failures=1",
                "failed (failures=1)",
                "1 failed",
                " failed in ",
            )
        ):
            return "proven"
        if any(
            s in low
            for s in (
                "importerror",
                "modulenotfound",
                "syntaxerror",
                "indentationerror",
                "no such file",
                "error during collection",
            )
        ):
            return "inconclusive"
        if "ok" in low and "ran" in low:
            return "not-proven"
        return "inconclusive"
    return "not-proven"


def prove(repo: Path, base: str, head: str, test_cmd: str, timeout: int) -> dict:
    if not test_cmd.strip():
        return {"result": "inconclusive", "reason": "no test command"}
    try:
        paths = changed_paths(repo, base, head)
    except subprocess.CalledProcessError as e:
        return {"result": "inconclusive", "reason": f"git diff failed: {e.output}"}
    has_tests, has_code = classify_changes(paths)
    if not has_tests or not has_code:
        return {
            "result": "not-applicable",
            "reason": "needs both test and non-test changes",
            "changed_tests": [p for p in paths if is_test_path(p)],
            "changed_code": [p for p in paths if is_production_path(p)],
        }
    scratch = Path(tempfile.mkdtemp(prefix="prove-test-"))
    try:
        try:
            subprocess.check_call(
                ["git", "clone", str(repo), str(scratch / "repo")],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.STDOUT,
            )
            wr = scratch / "repo"
            subprocess.check_call(
                ["git", "checkout", "-q", head],
                cwd=wr,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.STDOUT,
            )
            test_files = [p for p in paths if is_test_path(p)]
            prod_paths = [x for x in paths if is_production_path(x)]
            removed_add_only: list[str] = []
            for p in prod_paths:
                if exists_at_rev(repo, base, p):
                    subprocess.check_call(
                        ["git", "checkout", base, "--", p],
                        cwd=wr,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.STDOUT,
                    )
                else:
                    removed_add_only.append(p)
                    target = wr / p
                    if target.is_dir():
                        shutil.rmtree(target, ignore_errors=True)
                    else:
                        target.unlink(missing_ok=True)
        except subprocess.CalledProcessError as e:
            return {
                "result": "inconclusive",
                "reason": f"scratch git setup failed: {e}",
                "changed_tests": [p for p in paths if is_test_path(p)],
            }
        ec, out = run_test_cmd(test_cmd, wr, timeout)
        result = verdict_from_run(ec, out)
        if (
            result == "inconclusive"
            and removed_add_only
            and ec != 0
            and any(s in out.lower() for s in ("importerror", "modulenotfound"))
        ):
            result = "proven"
        return {
            "result": result,
            "exit_code": ec,
            "changed_tests": test_files,
            "reverted_code": [p for p in paths if is_production_path(p)],
            "tail": out[-4000:],
            "note": (
                "proven assumes --test-cmd exercises changed_tests; full-suite commands "
                "may misclassify when unrelated tests fail or pass."
            ),
        }
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--test-cmd", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    repo = Path(args.repo).resolve()
    payload = prove(repo, args.base, args.head, args.test_cmd, args.timeout)
    line = f"PROVE_TEST_WITHOUT_FIX {payload['result']}"
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(line)
        if payload.get("reason"):
            print(payload["reason"], file=sys.stderr)
    if payload["result"] == "proven":
        return 0
    if payload["result"] == "not-proven":
        return 2
    if payload["result"] == "not-applicable":
        return 3
    return 1


if __name__ == "__main__":
    sys.exit(main())
