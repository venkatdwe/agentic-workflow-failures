# Agentic Workflow Failures: the labs. You run these; the numbers land in your terminal.
# Needs Python 3.9+ and nothing else. `just` is optional: README.md lists the plain commands.
# List recipes:  just

# -u (unbuffered) matters: attempt 1 dies with os._exit(137), which skips the stdout flush.
py := "python3 -u"

# show all recipes
default:
    @just --list

# ── 01 · Two pull requests for one issue ─────────────────────────────────────
# crash inside node 4 (or another node: just lab-01-naive 6), re-run from scratch
lab-01-naive crash="4":
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} crash.py pipeline.py --mode naive --crash-at {{crash}} --attempt 1 || true
    {{py}} pipeline.py --mode naive --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# same crash, idempotency key checked before every write: no duplicates, work still repeated
lab-01-idempotent:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} crash.py pipeline.py --mode idempotent --crash-at 4 --attempt 1 || true
    {{py}} pipeline.py --mode idempotent --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# same crash, journal read at startup: the re-run resumes at the crashed node (just lab-01-durable 6)
lab-01-durable crash="4":
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} crash.py pipeline.py --mode durable --crash-at {{crash}} --attempt 1 || true
    {{py}} pipeline.py --mode durable --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# same crash; intent written before each action, and the in-doubt step asks the outside world first
lab-01-reconciled:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} crash.py pipeline.py --mode reconciled --crash-at 4 --attempt 1 || true
    {{py}} pipeline.py --mode reconciled --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# one failing part of four: send back the whole change, then only the part (extra flags pass through)
lab-01-return *args:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests
    echo "════════ return: batch ════════" && {{py}} slices.py --return batch {{args}}
    echo && echo "════════ return: unit ════════" && {{py}} slices.py --return unit {{args}}

# your turn: crash a step that charges a card and posts a message, re-run it, count both
lab-01-yourturn:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run/yourturn
    {{py}} crash.py your_turn.py --attempt 1 --crash || true
    {{py}} your_turn.py --attempt 2
    echo "──── check ────" && {{py}} your_turn.py --check

# guided tour: all six steps in the video's order, with a pause and a note before each
lab-01-tour:
    #!/usr/bin/env bash
    set -uo pipefail
    j() { "{{just_executable()}}" --justfile "{{justfile()}}" "$@"; }
    step() {
        echo; echo "════════════════════════════════════════════════════════════════"
        echo "  STEP $1 · $2"; echo "  $3"; echo "  Watch for: $4"
        echo "════════════════════════════════════════════════════════════════"
        read -r -p "  Press Enter to run it... " _ || true; echo
    }
    step 1 "No protection" "The agent opens a PR at node 4, gets killed, and the re-run starts from the top." "PRs in the world 2, duplicated outward 2, UNRECORDED outward 1"
    j lab-01-naive
    step 2 "Fix 1: the idempotency key" "Before each outward step, the agent checks the step's key against its ledger." "effect suppressed lines and 0 duplicated, but still 11 executions and 2 PRs"
    j lab-01-idempotent
    step 3 "Fix 2: the journal" "The agent reads its journal at startup and skips the steps that finished." "three SKIP lines and 8 executions, but still 2 PRs: the gap no journal closes"
    j lab-01-durable
    step 4 "Fix 3: reconciliation" "Before node 4 acts, it writes an intent. On restart it asks GitHub before doing anything." "in doubt ... adopted, then PRs in the world 1 and UNRECORDED 0"
    j lab-01-reconciled
    step 5 "Part 2: the agent's own check loop" "One of four parts fails its test. First the whole change goes back each lap, then only the failed part." "20 test runs vs 5, and new reds only when the whole change goes back"
    j lab-01-return
    step 6 "Your turn" "A signup step charges a card and posts a message, gets killed, and runs again." "two FAILs. Fix the two TODOs in your_turn.py until both say PASS"
    j lab-01-yourturn || true
    echo; echo "  Done. Every step: trust the verify block, not the log. The log says complete every time."

# all five, in the order the video walks them
lab-01: lab-01-naive lab-01-idempotent lab-01-durable lab-01-reconciled lab-01-return
