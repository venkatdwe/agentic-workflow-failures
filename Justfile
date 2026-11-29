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
    {{py}} pipeline.py --mode naive --crash-at {{crash}} --attempt 1 || true
    {{py}} pipeline.py --mode naive --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# same crash, idempotency key checked before every write: no duplicates, work still repeated
lab-01-idempotent:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} pipeline.py --mode idempotent --crash-at 4 --attempt 1 || true
    {{py}} pipeline.py --mode idempotent --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# same crash, journal read at startup: the re-run resumes at the crashed node (just lab-01-durable 6)
lab-01-durable crash="4":
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} pipeline.py --mode durable --crash-at {{crash}} --attempt 1 || true
    {{py}} pipeline.py --mode durable --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# same crash; intent written before each action, and the in-doubt step asks the outside world first
lab-01-reconciled:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests && rm -rf run
    {{py}} pipeline.py --mode reconciled --crash-at 4 --attempt 1 || true
    {{py}} pipeline.py --mode reconciled --attempt 2
    echo "──── verify ────" && {{py}} verify.py

# one failing part of four: send back the whole change, then only the part (extra flags pass through)
lab-01-return *args:
    #!/usr/bin/env bash
    set -euo pipefail
    cd 01-two-pull-requests
    echo "════════ return: batch ════════" && {{py}} slices.py --return batch {{args}}
    echo && echo "════════ return: unit ════════" && {{py}} slices.py --return unit {{args}}

# all five, in the order the video walks them
lab-01: lab-01-naive lab-01-idempotent lab-01-durable lab-01-reconciled lab-01-return
