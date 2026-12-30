# Wiring two-factor CR: review (Themis) + isolation (Themis)

Every engine and product PR should show **two** distinct checks (plus gate/tests):

| Check | What it enforces |
|-------|------------------|
| `review (Themis)` | **Central pack** `themis-agent/review-rules/[0-9]*.md` (via `build_review_prompt.sh`) **+** local `.cursor/rules/code-review.mdc` |
| `isolation (Themis)` | Portable isolation — checkout `themis-agent`, run `ci_isolation.sh` |

Runner cost pilot (`ubuntu-slim` for review/isolation): [CI-RUNNERS.md](./CI-RUNNERS.md).

## 0. Centralized review rules (no copy-paste across engines)

Canonical pack: [`review-rules/`](../review-rules/README.md).

| Goal | How |
|------|-----|
| Add a must-have for **all** Themis reviews | PR on **themis-agent**: add `review-rules/NN-name.md`, merge to `main` |
| Next review everywhere | Consumer `review` job checkouts themis (**unpinned `main`** for the pack) and runs `build_review_prompt.sh` — new files are inlined automatically |
| Prove rule changes help | PRs touching `review-rules/`: `tests/run_tests.sh` runs `check_rule_eval_static.sh` when `CURSOR_API_KEY` is absent on the **test** job; **live** `check_rule_eval_pr.sh` runs from `run_metered_review.sh` in **review (Themis)** (same `CURSOR_API_KEY` as the model review). Without any key, live eval is `not_evaluated` and fails |
| Product-specific blockers | Keep in local `code-review.mdc` only; must not weaken the pack |

### Review job shape

```yaml
  review:
    name: review (Themis)
    runs-on: ubuntu-slim
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/checkout@v4
        with:
          repository: mbugaiov/themis-agent
          # Unpinned = next shared rule on themis main applies without engine PR
          path: .themis-agent
      # … install cursor-agent …
      - name: Run Cursor code review
        env:
          CURSOR_API_KEY: ${{ secrets.CURSOR_API_KEY }}
          BASE: ${{ github.base_ref }}
        run: |
          git fetch origin "${BASE}" --quiet || true
          PROMPT="$(bash .themis-agent/scripts/build_review_prompt.sh \
            --pr "${{ github.event.pull_request.number }}" \
            --base "origin/${BASE}" \
            --label "${{ github.event.repository.name }}" \
            --local-rule .cursor/rules/code-review.mdc \
            --agents AGENTS.md \
            --themis-root .themis-agent)"
          printf '%s\n' "$PROMPT" > review-prompt.txt
          bash .themis-agent/scripts/run_metered_review.sh \
            --prompt-file review-prompt.txt \
            --text-out review.md \
            --usage-out usage.json \
            --seat review --agent Themis --ticket "${{ github.event.pull_request.number }}" || true
```

The wrapper also writes `review.stream.jsonl` when `--stream-out` is passed. CI uploads `usage.json` and `review.md`. The stream file stays on the runner.

**Do not** hardcode individual `review-rules/NN-*.md` paths in consumer prompts —
the builder loads the whole pack.

Isolation / follow-up scripts may stay on a **pinned** SHA via `ensure_themis_agent.sh`
for stability; the **review rules pack** should float on `main` so policy updates
propagate without control-C/V across engines.

**Reviewers:** do **not** Blocking-flag unpinned review + pinned isolation/ensure — that split is required. See `review-rules/40-wiring-review-float.md`.

## 1. Engine repos (`dev-agent`, `qa-agent`, `ux-agent`, `themis-agent`)

Add a parallel job in `.github/workflows/code-review.yml`:

```yaml
  review:
    name: review (Themis)
    # … build_review_prompt.sh as above …

  isolation:
    name: isolation (Themis)
    if: github.event.pull_request.draft == false
    runs-on: ubuntu-slim
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/checkout@v4
        with:
          repository: mbugaiov/themis-agent
          path: .themis-agent
      - name: Install Cursor CLI
        run: |
          curl -fsSL https://cursor.com/install | bash
          echo "$HOME/.cursor/bin" >> "$GITHUB_PATH"
          echo "$HOME/.local/bin" >> "$GITHUB_PATH"
      - name: isolation (Themis)
        env:
          CURSOR_API_KEY: ${{ secrets.CURSOR_API_KEY }}
          BASE: ${{ github.base_ref }}
        run: |
          git fetch origin "${BASE}" --quiet || true
          bash .themis-agent/scripts/ci_isolation.sh --mode engine --base "origin/${BASE}"
```

Or use the composite action (same repo as this file):

```yaml
      - uses: mbugaiov/themis-agent/.github/actions/run-isolation@main
        with:
          mode: engine
          base-ref: origin/${{ github.base_ref }}
          cursor-api-key: ${{ secrets.CURSOR_API_KEY }}
```

Update auto-merge required check names to include `review (Themis)` and `isolation (Themis)`.

## 2. Product repos (Pantheon / LRM)

Mode=`product`. Pass peer tenants so cross-product leaks fail the scan:

```bash
bash .themis-agent/scripts/ci_isolation.sh --mode product \
  --base origin/main \
  --peer-pattern 'qa_lab_resource|lab-test-booking|lab-rm\.|LAB_RM_'
```

Pantheon review job should also use `build_review_prompt.sh` (same as engines).

LRM (Bitbucket): parallel step `Isolation (Themis)` next to `Cursor code review` / rename review to `Review (Themis)`.

## 3. Local / agent sub-step

Still optional in `code-review.mdc`:

```bash
bash "$THEMIS_AGENT_PATH/scripts/isolation_scan.sh" --mode engine --root "$PWD"
```

Primary enforcement is the **CI check** `isolation (Themis)`, not a section inside the project review comment.

## 4. Follow-ups (Suggestions / Risks) before merge

See [FOLLOWUPS.md](./FOLLOWUPS.md). Engines must run `check_review_followups_disposed.sh` (from this repo under `.themis-agent`) after required checks are green — in `wait_*_pipeline` and auto-merge — so Suggestions/Risks are fixed or filed as **one batched** backlog issue before merge.

### Wiring matrix

| Stack | `THEMIS_FOLLOWUP_SCM` | `THEMIS_FOLLOWUP_TRACKER` | Notes |
|-------|----------------------|---------------------------|-------|
| GitHub engines (Pantheon, Iris, Hephaestus, …) | `github` (default) | `github` (default) | Same-repo GitHub Issues; dispose marker on PR comments |
| Bitbucket + Jira products (e.g. SolArk / LRM) | `bitbucket` | `jira` | Review + dispose on BB PR; **one** Jira Task under `THEMIS_FOLLOWUP_JIRA_EPIC` with `themis-followup` + `impl-dev` |

Transport implementation: `scripts/followups_transport.py` (injectable for unit tests).

**Bitbucket Pipeline** — after `Review (Themis)` posts the review comment, add a step:

```bash
export THEMIS_FOLLOWUP_SCM=bitbucket
export THEMIS_FOLLOWUP_TRACKER=jira
# BITBUCKET_* + JIRA_* creds (see FOLLOWUPS.md)
bash .themis-agent/scripts/check_review_followups_disposed.sh "$BITBUCKET_PR_ID"
# when gated items remain:
# bash .themis-agent/scripts/dispose_review_followups.sh "$BITBUCKET_PR_ID" triage.json --from-comment
```

GitHub auto-merge workflows keep the existing env (no `THEMIS_FOLLOWUP_*` transport vars required).

## 5. Prove new tests fail without the fix (`prove_test_without_fix`)

Run from a **dedicated test job** (no `CURSOR_API_KEY`, no review secrets). The script
uses a scratch **git clone** in a temp directory (not `git worktree`), keeps HEAD test
changes, reverts non-test production paths to `--base`, runs `--test-cmd`, and prints JSON
for reviewers.

### CI job shape (GitHub Actions)

```yaml
  prove-regression-tests:
    name: prove tests without fix
    needs: [test]   # run after unit tests; not in review (Themis)
    if: github.event.pull_request.draft == false
    runs-on: ubuntu-latest   # not on ubuntu-slim pilot; see CI-RUNNERS.md
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/checkout@v4
        with:
          repository: mbugaiov/themis-agent
          path: .themis-agent
      - name: Prove changed tests fail without fix
        id: prove
        run: |
          set +e
          bash .themis-agent/scripts/prove_test_without_fix.sh \
            --base "origin/${{ github.base_ref }}" \
            --head HEAD \
            --test-cmd 'python3 -m pytest -q tests/test_foo.py' \
            --json > prove.json
          ec=$?
          echo "exit_code=$ec" >> "$GITHUB_OUTPUT"
          cat prove.json
          exit 0
      - uses: actions/upload-artifact@v4
        with:
          name: prove-test-without-fix
          path: prove.json
      - name: Comment prove result on PR
        if: always()
        uses: actions/github-script@v7
        with:
          script: |
            const fs = require('fs');
            const payload = JSON.parse(fs.readFileSync('prove.json', 'utf8'));
            const body = `### Prove test without fix\n\n\`\`\`json\n${JSON.stringify(payload, null, 2)}\n\`\`\``;
            github.rest.issues.createComment({
              issue_number: context.issue.number,
              owner: context.repo.owner,
              repo: context.repo.repo,
              body,
            });
      - name: Fail bug-fix PR when not proven
        if: contains(github.event.pull_request.labels.*.name, 'bugfix')
        run: |
          test "${{ steps.prove.outputs.exit_code }}" != "2"
```

Use `origin/${{ github.base_ref }}` only after `git fetch origin "${{ github.base_ref }}"`.
`fetch-depth: 0` is required so `base...head` diffs and checkouts succeed.

Scope `--test-cmd` to **`changed_tests`** from the JSON output (or an explicit path list),
not an entire suite — unrelated failures can yield false `proven` / `not-proven`. On a
first CI pass you may run with a broad command to collect `changed_tests`, then pin a
scoped command in workflow YAML once paths stabilize.

Only paths in `base...head` are reverted in the scratch clone; fixes outside that range stay
at HEAD and can skew results — keep fix + test in the same PR diff.

Production files **added only on `head`** (missing at `base`) are removed in the scratch
clone instead of `git checkout base -- path` (which would fail).

### Exit codes and gating

| Script exit | `result` | Reviewer action |
|-------------|----------|-------------------|
| `0` | `proven` | Changed tests failed on assertion after reverting code — good regression signal |
| `2` | `not-proven` | **Blocking** on bug-fix PRs; Suggestion on other change types |
| `3` | `not-applicable` | No paired test+code change in diff |
| `1` | `inconclusive` | Build/import/timeout or unrecognized failure — **never** treat as `proven`; manual review |

`--test-cmd` is executed with `shell=True` — pass only **workflow-authored** command strings,
never PR-controlled input.

Heuristic classification (`verdict_from_run`) matches common `unittest`/`pytest` stdout patterns;
minimal or truncated runner logs may yield `inconclusive` instead of `proven` — gate accordingly.
