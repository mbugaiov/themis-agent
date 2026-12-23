# Themis (central review + isolation engine)

**Themis** owns:

1. **Centralized PR code-review rules** (`review-rules/`) applied by every
   `review (Themis)` job via `scripts/build_review_prompt.sh`.
2. **Isolation / consistency** scanners (`themis-isolation`, `ci_isolation.sh`).

| Layer | Owner |
|-------|--------|
| Shared must-haves (tests, output contract, description, reuse, …) | **This repo** `review-rules/` |
| Language, architecture, product DoD extras | Consumer `code-review.mdc` (must not weaken shared pack) |
| Customer/project leaks, secrets, engine consistency | **This engine** (`themis-isolation`) |

Add a shared rule once → merge to `main` → next review on every wired repo loads it
(no per-engine copy-paste). See `docs/WIRING.md` and `review-rules/README.md`.

## Modes

- **`engine`** — tracked files must not contain live customer/project slugs, epic keys,
  host paths, STG URLs, or secrets. Skills/rules/docs stay portable.
- **`product`** — this tenant’s names are OK; **other** tenants’ identifiers, shared
  secrets, and cross-customer copy-paste are blockers.

## Prove new tests fail without the fix

`scripts/prove_test_without_fix.sh` uses a **scratch git clone** (temp dir, not `git worktree`), keeps HEAD test changes,
reverts non-test **production** paths to `--base` (docs/README edits are ignored for
applicability), and runs your `--test-cmd`. Results: `proven`,
`not-proven`, `inconclusive`, `not-applicable`. Run from the **test** CI job (no secrets),
not review:

```bash
bash scripts/prove_test_without_fix.sh \
  --base origin/main --head HEAD \
  --test-cmd 'python3 -m pytest -q tests/' --json
```

Wire the JSON into a PR comment or artifact for reviewers. See `docs/WIRING.md`.

## Quickstart

```bash
git clone git@github.com:mbugaiov/themis-agent.git
cd themis-agent
bash scripts/isolation_scan.sh --mode engine --root /path/to/dev-agent
```

Wire into existing CR: see `docs/WIRING.md`. Skills: `themis-isolation`, `themis-code-review`.
