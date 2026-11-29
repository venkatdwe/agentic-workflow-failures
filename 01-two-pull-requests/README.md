# Lab repro 01 — Two pull requests for one issue

Every number in the piece comes from here. Nothing in the module is a vendor
benchmark or a figure from a blog post: you run these commands and read
the counts off your own terminal.

Stdlib Python only — no services, no API keys, no containers. The "work" in
each node is a 0.30s sleep, because what is being measured is the **return
path**, not a model.

## Run it

```bash
just lab-01-naive        # no journal, no idempotency key
just lab-01-idempotent   # key checked before every write, still no journal
just lab-01-durable      # journal read at startup — the re-run resumes
just lab-01-reconciled   # intent written first; the in-doubt step asks the outside world
just lab-01-return        # batch return vs unit return, same failure
```

Each of the first four resets `run/`, runs attempt 1 with a hard crash inside
node 4 (`os._exit(137)` — no flush, no `finally`), then runs attempt 2, then
prints `verify.py`.

## The workflow

A coding agent on one issue: `read_issue` → `plan_change` → `push_branch` →
`open_pr` → `post_comment` → `run_tests` → `update_status`. Four of the seven
reach **outside the process** — a model call that costs money, a branch on a
remote, a pull request, a comment somebody gets notified about.

The crash lands inside `open_pr`, **after** the pull request exists and
**before** anything records that it does.

## What was measured here (2026-11-28, this machine)

| mode | executions | ledger rows | duplicate rows | duplicated outward | unrecorded outward | work redone |
|---|---|---|---|---|---|---|
| naive | 11 | 10 | 3 | **2** | **1** | 1.20s |
| idempotent | 11 | 7 | 0 | 0 | **1** | 1.20s |
| durable | 8 | 7 | 0 | 0 | **1** | 0.30s |
| reconciled | 7 | 7 | 0 | 0 | 0 | 0.00s |

Read the unrecorded column first. **Neither the key nor the journal moves it.** It
is the pull request that was opened and then lost: the step did the thing, the
process died before writing it down, and the re-run had no way to know from its
own notes. That column is at-least-once, measured rather than asserted. Only
reconciliation clears it: the step wrote its intent first, so the re-run knows it
is in doubt, asks GitHub (here, `run/world.jsonl`), finds the pull request and
records it instead of opening a second one.

How the lab can claim it: an execution the process *survived* always leaves a
trace — either a ledger row, or a recorded decision not to write one. Subtract
both from the execution count and what remains is the effect that happened in
the world with nothing on disk saying so.

Read the middle row twice. The key stopped both duplicate outward effects and
saved not one second of work — 11 executions, same as naive. The journal is what
got the re-run down to 8. Two different jobs, and most write-ups conflate them
under the word "retries".

Return path — the agent's change touches four parts of the code, and one fails
its test. The check loop sends the failure back and tries again, up to 5 laps:

| what goes back each lap | laps | parts redone | test runs, in all | passing parts rewritten | new reds |
|---|---|---|---|---|---|
| whole change (batch) | 5, still red | 16 | 20 | 9 | **5** |
| only the failing part (unit, scoped) | 2, done | 1 | 5 | 0 | 0 |

Sending back the whole change turned one red into two on lap 2, and the reds
kept moving from part to part until the loop hit its cap. That is one seeded
draw (`--seed 7`); other seeds settle sooner or later, but the whole-change
loop never costs fewer test runs than sending back only the failing part.

## Exact vs modeled

**Exact** (counted from `run/*.jsonl`, reproducible on any machine): node
executions, ledger rows, duplicate rows, duplicated and unrecorded outward
effects, units re-executed, re-verification count, how many correct units came
back with a different output hash.

**Modeled**: `slices.py --redo-fail-rate` (default 0.25, seeded with `--seed 7`) — the
probability that re-verifying an already-correct unit goes red for an unrelated
reason. Your real number is measurable in your own system; this lab cannot
measure it for you, so it states the assumption instead of assuming zero.
Change `--redo-fail-rate 0` and the batch column loses its collateral reds while still
costing 4 re-executions and 8 re-verifications — the structural waste survives
without any variance at all.

## Files

| file | what it is |
|---|---|
| `pipeline.py` | the 7-node pipeline; `--mode naive/idempotent/durable/reconciled`, `--crash-at N` |
| `verify.py` | reads `run/` and counts the damage; computes nothing it cannot see |
| `slices.py` | batch return vs unit return, with verdict records written to `run/` |
| `run/ledger.jsonl` | one row per recorded effect — the thing a duplicate corrupts |
| `run/suppressed.jsonl` | writes the idempotency key prevented — a decision the process survived to make |
| `run/journal.jsonl` | completed-node journal with each node's result, replayed on restart (durable and reconciled modes) |
| `run/exec_log.jsonl` | one row per node **execution**, repeats included |
| `run/world.jsonl` | the outside world: every branch and pull request that exists, whatever the process remembers |
| `run/adopted.jsonl` | in-doubt steps reconciliation found already done in the world, and recorded instead of re-running |
