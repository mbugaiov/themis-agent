# GitHub Actions runners (`ubuntu-slim` pilot)

Cost: `ubuntu-slim` (~$0.002/min) vs `ubuntu-latest` (~$0.006/min) on GitHub-hosted runners.

## themis-agent (pilot)

| Workflow | Job | Runner | Notes |
|----------|-----|--------|-------|
| `ci.yml` | `test` | `ubuntu-slim` | `actions/setup-python@v5` → 3.12 |
| `auto-merge.yml` | merge waiter | `ubuntu-slim` | `gh` via workflow (see job) |
| `code-review.yml` | `review (Themis)`, `isolation (Themis)` | `ubuntu-slim` | Pilot for ticket themis-agent#50 |

### Tools used by review + isolation on `ubuntu-slim`

No extra setup steps are required beyond what the jobs already install:

- **git** — `actions/checkout@v4` + `git fetch` for diff base
- **bash** — all review/isolation scripts
- **curl** — Cursor CLI install (`curl -fsSL https://cursor.com/install`)
- **python3** — `scripts/record_usage.py`, isolation helpers (stdlib; same as on `ubuntu-latest` in practice)

Not required in these jobs:

- **`gh` CLI** — PR comments use `actions/github-script@v7`, not `gh`
- **Pinned Python** — review/isolation do not call `setup-python`; if a future change needs 3.12+, add the same `setup-python` block as `ci.yml`

### Fleet rollout checklist

When moving `review (Themis)` / `isolation (Themis)` (or equivalent) on other repos:

1. Set `runs-on: ubuntu-slim` and `timeout-minutes: 15` on each job.
2. Open a pilot PR and confirm `test`, `review (Themis)`, and `isolation (Themis)` are green.
3. If a job fails with missing tooling, add the minimal setup step (usually `setup-python` or an explicit `apt` package) **once** in that workflow — do not revert to `ubuntu-latest` without documenting why.

Engines to roll out after this pilot: `3b-factory-monitoring`, `3b-factory`, `kairos-agent`, `dev-agent`.
