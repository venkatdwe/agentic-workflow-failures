# Lab repro 01 — Two pull requests for one issue

The video: https://youtu.be/JqoyXqhXQRg

Every number in the piece comes from here. Nothing in the module is a vendor
benchmark or a figure from a blog post: you run these commands and read
the counts off your own terminal.

Stdlib Python only — no services, no API keys, no containers.

**This is a simulator.** Nothing calls GitHub or a model. Each step sleeps for
0.30s of "work" and prints the call a real agent would make (`gh pr create`,
`git push`, a model call). The outside world, the pull requests and branches
that exist on GitHub's side, is the file `run/world.jsonl`. Two things are
real: the crash, a SIGKILL sent from outside by `crash.py` the way an
out-of-memory killer or a deploy sends one, and the counting in `verify.py`.
What is being measured is the **return path** after a crash, not a model.

## Run it

```bash
just lab-01-naive        # no journal, no idempotency key
just lab-01-idempotent   # key checked before every write, still no journal
just lab-01-durable      # journal read at startup — the re-run resumes
just lab-01-reconciled   # intent written first; the in-doubt step asks the outside world
just lab-01-return       # batch return vs unit return, same failure
just lab-01-yourturn     # your turn: fix a step so a crash can't charge twice
```

Each of the first four resets `run/` and runs attempt 1 under `crash.py`. Node
4 opens its pull request, signals that it has reached that point, and `crash.py`
kills it with SIGKILL (exit 137): no flush, no `finally`, nothing after that line
runs. Then attempt 2 runs, then `verify.py` counts what happened.

## Walk through it

Run the steps in this order; each adds one thing to the step before. Or run
`just lab-01-tour`, which runs all six with a note and a pause before each.

**One rule for every step: read the `verify` block, not the agent's log.** The
log says "complete" every time. The leftovers only show up in the counts.

**1. `just lab-01-naive`: no protection.**
The agent opens a pull request at node 4, gets killed (`kill -9 sent`), and the
re-run starts from the top. Predict: how many pull requests exist afterwards?
Check `PRs in the world 2`, `duplicated outward 2` (a second push, a second
model call) and `UNRECORDED outward 1`: the first PR happened, and nothing on
disk knows. Then compare `run/world.jsonl` (GitHub's side) with
`run/ledger.jsonl` (what the agent wrote down).

**2. `just lab-01-idempotent`: fix 1, the key.**
Before each outward step, the agent checks the step's key against its ledger.
Predict: do the duplicates go away? Does the repeated work? Check the
`work redone, effect suppressed` lines and `duplicated outward 0`, but still
`node executions 11` and 2 pull requests. A key stops duplicates, not repeated
work, and it can't stop the PR that was never written down.

**3. `just lab-01-durable`: fix 2, the journal.**
The agent reads `run/journal.jsonl` at startup and skips finished steps.
Predict: where does the re-run start? Check three `SKIP (journal says done)`
lines and `node executions 8`, but still 2 pull requests and `UNRECORDED 1`.
Open `run/journal.jsonl`: node 4 has no done line, because the crash landed
between doing it and writing it down. No journal closes that gap.

**4. `just lab-01-reconciled`: fix 3, reconciliation.**
Before node 4 acts, the agent writes an intent line. On restart it finds the
intent with no done line, and asks GitHub (`run/world.jsonl`) before doing
anything. Check `in doubt: world has agent/issue-42-a1 -> adopted`, then
`PRs in the world 1` and `UNRECORDED outward 0`. The intent line is in
`run/journal.jsonl`, the decision in `run/adopted.jsonl`.

**5. `just lab-01-return`: part 2, the agent's own check loop.**
No crash this time. One of four parts fails its test. First the whole change
goes back every lap, then only the failed part. Check 5 laps, 20 test runs and 5
new reds against 2 laps and 5 test runs. Then run
`just lab-01-return --redo-fail-rate 0`: 8 test runs against 5, even when no
rewrite ever breaks anything.

**6. `just lab-01-yourturn`: write the fix yourself.**
Expect two FAILs. Fix the two TODOs in `your_turn.py` until both say PASS.

## Your turn

`your_turn.py` is one step of a signup agent: it charges a card through a
provider that accepts an idempotency key, and posts a welcome message to a chat
service that does not. `just lab-01-yourturn` crashes it between doing and
recording, re-runs it, and counts. As shipped it prints two FAILs: two charges,
two messages. Fix the two TODOs until both say PASS. The answer is at the end of
`EXERCISE.md`.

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
| `crash.py`, `crashpoint.py` | the outside kill: a step signals its worst moment, `crash.py` sends SIGKILL |
| `your_turn.py` | the hands-on task: make a charge and a chat post safe to run twice |
| `run/ledger.jsonl` | one row per recorded effect — the thing a duplicate corrupts |
| `run/suppressed.jsonl` | writes the idempotency key prevented — a decision the process survived to make |
| `run/journal.jsonl` | completed-node journal with each node's result, replayed on restart (durable and reconciled modes) |
| `run/exec_log.jsonl` | one row per node **execution**, repeats included |
| `run/world.jsonl` | the outside world: every branch and pull request that exists, whatever the process remembers |
| `run/adopted.jsonl` | in-doubt steps reconciliation found already done in the world, and recorded instead of re-running |
