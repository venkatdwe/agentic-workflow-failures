# Agentic Workflow Failures

The labs for a video series on how agent workflows fail in production, quietly,
and how to fix them. Every number in the videos comes from a script in this
repo that you can run yourself.

The labs are simulators. Nothing calls GitHub or a model: each step prints the
call a real agent would make, and the outside world is a file. The crash is
real (a SIGKILL sent from outside, mid-step), and so is the counting.

Plain Python 3.9+, standard library only. No services, no API keys, no
containers. Each lab runs in under a minute.

## Start here

```bash
git clone https://github.com/venkatdwe/agentic-workflow-failures.git
cd agentic-workflow-failures
just lab-01-tour     # guided: six steps, a note and a pause before each
```

Or `just lab-01` to run them all without pauses. The step-by-step guide, with what to
watch for in each, is in [01-two-pull-requests/README.md](01-two-pull-requests/README.md#walk-through-it).

`just` is a small command runner (`brew install just`, or see
[just.systems](https://just.systems)). Run `just` on its own to list the recipes.

## The labs

| # | Lab | Video | What it shows |
|---|---|---|---|
| 01 | [Two pull requests for one issue](01-two-pull-requests/) | [Watch](https://youtu.be/JqoyXqhXQRg) | An agent crashes mid-run and opens a second pull request on restart. Fix it with an idempotency key, a journal and reconciliation, then see what the agent's own check loop costs when it sends back the whole change. |

Each lab folder has a `README.md` (what is measured and how) and an
`EXERCISE.md` (predict the result, then run it).

**Your turn.** `just lab-01-yourturn` crashes a signup step that charges a card
and posts a message, then re-runs it. As shipped it charges twice. Fix the two
TODOs in `01-two-pull-requests/your_turn.py` until it prints PASS.

## Lab 01 without `just`

```bash
cd 01-two-pull-requests

# naive: crash inside node 4, then re-run from scratch
rm -rf run
python3 -u crash.py pipeline.py --mode naive --crash-at 4 --attempt 1
python3 -u pipeline.py --mode naive --attempt 2
python3 verify.py

# swap --mode for idempotent, durable or reconciled to see each fix

# the check loop: send back the whole change, then only the failing part
python3 slices.py --return batch
python3 slices.py --return unit

# your turn
rm -rf run/yourturn
python3 -u crash.py your_turn.py --attempt 1 --crash
python3 -u your_turn.py --attempt 2
python3 your_turn.py --check
```

## License

MIT
