#!/usr/bin/env python3
"""Rule-eval: majority vote over review outputs and baseline/candidate comparison."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

# Reuse gate parser from review_gate (same repo).
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))
from review_gate import review_has_blockers  # noqa: E402


RUNS_PER_CASE = 3
CASE_DIRS = ("bad", "good")


def _case_root(rule_eval_root: Path) -> Path:
    return rule_eval_root


def list_cases(rule_eval_root: Path) -> list[dict[str, Any]]:
    root = _case_root(rule_eval_root)
    out: list[dict[str, Any]] = []
    for bucket in CASE_DIRS:
        bdir = root / bucket
        if not bdir.is_dir():
            continue
        expect_blocked = bucket == "bad"
        for case_dir in sorted(bdir.iterdir()):
            if not case_dir.is_dir():
                continue
            meta_path = case_dir / "case.json"
            if not meta_path.is_file():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            cid = str(meta.get("id") or case_dir.name)
            rule = str(meta.get("rule") or "")
            diff_path = case_dir / "diff.txt"
            if not diff_path.is_file():
                raise SystemExit(f"rule_eval: missing diff.txt for case {cid}")
            out.append(
                {
                    "id": cid,
                    "bucket": bucket,
                    "expect_blocked": bool(meta.get("expect_blocked", expect_blocked)),
                    "rule": rule,
                    "dir": case_dir,
                    "diff": diff_path.read_text(encoding="utf-8"),
                    "pr_body": (case_dir / "pr_body.txt").read_text(encoding="utf-8")
                    if (case_dir / "pr_body.txt").is_file()
                    else "",
                }
            )
    return out


def majority_blocked(run_verdicts: list[bool]) -> bool:
    if not run_verdicts:
        return False
    blocked = sum(1 for v in run_verdicts if v)
    return blocked > len(run_verdicts) // 2


def case_eval_ok(
    expect_blocked: bool,
    run_blocked: list[bool],
    run_errors: list[bool] | None = None,
) -> bool:
    """Any agent/infra error fails the case — errors do not count as synthetic block votes."""
    if run_errors and any(run_errors):
        return False
    return majority_blocked(run_blocked) == expect_blocked


def verdicts_from_texts(texts: list[str]) -> list[bool]:
    return [review_has_blockers(t) for t in texts]


def build_result_payload(
    *,
    status: str,
    cases: dict[str, dict[str, Any]],
    reason: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"status": status, "runs_per_case": RUNS_PER_CASE, "cases": cases}
    if reason:
        payload["reason"] = reason
    return payload


def compare_eval(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    new_rule_stems: set[str] | None = None,
    case_catalog: list[dict[str, Any]] | None = None,
) -> tuple[bool, list[str]]:
    """Return (ok, error_messages)."""
    errors: list[str] = []
    if baseline.get("status") != "evaluated" or candidate.get("status") != "evaluated":
        errors.append("baseline and candidate must both have status=evaluated")
        return False, errors

    b_cases = baseline.get("cases") or {}
    c_cases = candidate.get("cases") or {}

    for cid, b in b_cases.items():
        if b.get("bucket") != "bad":
            continue
        if not b.get("majority_blocked"):
            continue
        c = c_cases.get(cid)
        if not c:
            errors.append(f"regression: baseline caught bad case {cid} but candidate missing")
            continue
        if not c.get("majority_blocked"):
            errors.append(f"regression: baseline caught {cid}, candidate missed")

    for cid, c in c_cases.items():
        if c.get("bucket") != "good":
            continue
        if c.get("majority_blocked"):
            errors.append(f"false block: good case {cid} blocked by candidate")

    if new_rule_stems and case_catalog:
        cases_by_rule: dict[str, list[str]] = {}
        for row in case_catalog:
            r = row.get("rule") or ""
            if r:
                cases_by_rule.setdefault(r, []).append(row["id"])
        for stem in sorted(new_rule_stems):
            ids = cases_by_rule.get(stem, [])
            bad_ids = [i for i in ids if i.startswith("bad-")]
            if not bad_ids:
                errors.append(f"new rule {stem} requires at least one bad-* case with rule={stem}")
                continue
            caught = any(c_cases.get(i, {}).get("majority_blocked") for i in bad_ids)
            if not caught:
                errors.append(f"new rule {stem}: no bad case majority-blocked by candidate")

    return len(errors) == 0, errors


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_cases_lock(rule_eval_root: Path) -> dict[str, str]:
    lock: dict[str, str] = {}
    root = _case_root(rule_eval_root)
    for bucket in CASE_DIRS:
        bdir = root / bucket
        if not bdir.is_dir():
            continue
        for p in sorted(bdir.rglob("*")):
            if p.is_file() and p.name != ".gitkeep":
                rel = str(p.relative_to(root))
                lock[rel] = file_sha256(p)
    fixtures = root / "fixtures"
    if fixtures.is_dir():
        for p in sorted(fixtures.rglob("*")):
            if p.is_file():
                rel = str(p.relative_to(root))
                lock[rel] = file_sha256(p)
    manifest = root / "cases.lock.json"
    if manifest.is_file():
        lock["cases.lock.json"] = file_sha256(manifest)
    return lock


_RULE_FILE = re.compile(r"^review-rules/(\d+[^/]*)\.md$")


def review_rule_stems_from_diff(diff_text: str) -> set[str]:
    stems: set[str] = set()
    for line in diff_text.splitlines():
        if not line.startswith("+++") and not line.startswith("---") and not line.startswith("diff "):
            continue
        for part in line.split():
            if part.startswith("review-rules/") and part.endswith(".md"):
                m = _RULE_FILE.match(part.lstrip("ab/"))
                if m:
                    stems.add(m.group(1))
        if "review-rules/" in line:
            m = re.search(r"review-rules/(\d+[^/\s]+)\.md", line)
            if m:
                stems.add(m.group(1))
    # Also parse added files from diff headers
    for line in diff_text.splitlines():
        m = re.match(r"^\+\+\+ b/(review-rules/\d+[^/]+\.md)", line)
        if m:
            stem = m.group(1).replace("review-rules/", "").replace(".md", "")
            stems.add(stem)
    return stems


def lock_violations(changed_paths: list[str], lock: dict[str, str], _rule_eval_root: Path) -> list[str]:
    """Locked case files must not change in the same PR that touches review-rules/."""
    prefix = "tests/rule-eval/"
    skip = {"cases.lock.json", "fixtures/baseline-eval.json", "README.md"}
    violations: list[str] = []
    for p in changed_paths:
        if not p.startswith(prefix):
            continue
        rel = p[len(prefix) :]
        if rel in skip or rel.startswith("fixtures/"):
            continue
        if rel in lock:
            violations.append(f"immutable case changed: {p}")
    return violations