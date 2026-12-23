#!/usr/bin/env python3
"""Run rule-eval cases against the model (requires CURSOR_API_KEY)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from review_gate import review_has_blockers  # noqa: E402
from rule_eval_lib import (  # noqa: E402
    RUNS_PER_CASE,
    build_result_payload,
    case_eval_ok,
    list_cases,
    majority_blocked,
)


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: eval_rules_run.py <out.json> [--rules-override DIR]", file=sys.stderr)
        return 2
    out_path = Path(sys.argv[1])
    rules_override = ""
    if "--rules-override" in sys.argv:
        i = sys.argv.index("--rules-override")
        rules_override = sys.argv[i + 1]

    rule_eval_root = _ROOT / "tests" / "rule-eval"
    cases_meta = list_cases(rule_eval_root)
    tmp = Path(tempfile.mkdtemp(prefix="rule-eval-"))
    try:
        case_results: dict[str, dict] = {}

        for row in cases_meta:
            cid = row["id"]
            case_dir = row["dir"]
            prompt_args = [
                "bash",
                "scripts/build_rule_eval_prompt.sh",
                "--case-dir",
                str(case_dir),
                "--themis-root",
                ".",
            ]
            if rules_override:
                prompt_args += ["--rules-override", rules_override]
            prompt = subprocess.check_output(prompt_args, text=True, cwd=_ROOT)
            prompt_file = tmp / f"{cid}.prompt.txt"
            prompt_file.write_text(prompt, encoding="utf-8")
            run_blocked: list[bool] = []
            run_errors: list[bool] = []
            for run in range(RUNS_PER_CASE):
                text_out = tmp / f"{cid}-run{run}.md"
                usage_out = tmp / f"{cid}-run{run}.json"
                env = {**os.environ, "RULE_EVAL_INNER": "1"}
                run_ec = subprocess.call(
                    [
                        "bash",
                        "scripts/run_metered_review.sh",
                        "--prompt-file",
                        str(prompt_file),
                        "--text-out",
                        str(text_out),
                        "--usage-out",
                        str(usage_out),
                        "--seat",
                        "rule-eval",
                        "--agent",
                        "Themis",
                        "--ticket",
                        cid,
                    ],
                    cwd=_ROOT,
                    env=env,
                )
                if run_ec != 0:
                    run_errors.append(True)
                    run_blocked.append(True)
                    continue
                text = text_out.read_text(encoding="utf-8") if text_out.is_file() else ""
                if not text.strip():
                    run_errors.append(True)
                    run_blocked.append(True)
                    continue
                run_errors.append(False)
                run_blocked.append(review_has_blockers(text))
            maj = majority_blocked(run_blocked)
            case_results[cid] = {
                "bucket": row["bucket"],
                "rule": row["rule"],
                "expect_blocked": row["expect_blocked"],
                "runs_blocked": run_blocked,
                "run_errors": run_errors,
                "majority_blocked": maj,
                "ok": case_eval_ok(row["expect_blocked"], run_blocked, run_errors),
            }

        payload = build_result_payload(status="evaluated", cases=case_results)
        out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        failed = [cid for cid, c in case_results.items() if not c["ok"]]
        if failed:
            print("RULE_EVAL_FAIL cases=" + ",".join(failed), file=sys.stderr)
            return 1
        print("RULE_EVAL_OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())