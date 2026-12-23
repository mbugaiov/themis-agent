# themis-agent `review_gate.py` vs shared canonical

`shared/scripts/review_gate.py` is the **common** copy (identical across kairos-agent, qa-agent, usage-agent, etc.).

`themis-agent/scripts/review_gate.py` intentionally differs:

| Area | Common | themis-agent |
|------|--------|----------------|
| `ends_with_lgtm()` | absent | allows `### Seat started` preamble before LGTM verdict line |
| `NO_OUTPUT_PLACEHOLDER` | fails reviews with Cursor “no output” placeholder | not used |
| `REVIEW_GATE_FIXTURES` dict | documents fixture set in-module | absent |
| Missing `## Blocking issues` | always **fail** | **pass** if last non-empty line is LGTM |
| Empty blocking section | **fail** | **fail** (same) |
| stderr messages | shorter | distinguishes missing section vs empty section |

Rollout ticket **factory-core#16** will sync engines one at a time; themis needs a follow-up to either adopt shared + themis-only wrapper or keep a documented fork.