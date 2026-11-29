#!/usr/bin/env python3.11
"""A 7-node agent workflow that dies at node 4, three ways.

The question this reproduction answers: when a graph crashes mid-run, what
does the re-run actually cost? Not in theory — in ledger rows and seconds,
counted.

Three modes, same seven nodes, same crash:

  naive       no journal, no idempotency key. The re-run starts at n1.
  idempotent  idempotency key checked against the ledger before every write.
              The re-run still starts at n1.
  durable     a journal of completed nodes, read at startup. The re-run
              resumes at n4.
  reconciled  durable, plus an INTENT written to the journal before every
              outward action. On restart, a step with an intent and no result
              is in doubt: instead of guessing, it asks the outside world
              (run/world.jsonl — what exists on GitHub's side, not ours)
              whether the thing is already there, and adopts it if so.

The workflow is a coding agent: read an issue, plan the change, push a
branch, open a pull request, comment, test, update status. Four of its seven
nodes reach OUTSIDE the process — a model call that costs money, a branch
that appears on a remote, a pull request, a comment somebody gets notified
about. Those are the rows in run/ledger.jsonl, and a duplicate row is a
second thing that happened in the world.

The crash lands inside `open_pr`, AFTER the pull request exists and BEFORE
anything records that it does. That ordering is not a detail — it is why the
re-run opens a second PR, and why no journal can stop it.

Data flows between nodes, as in a real agent: the issue text feeds the plan,
the plan feeds the branch, the branch feeds the pull request, the PR number
feeds the comment. In durable and reconciled modes the journal saves each
node's RESULT, and a restart hands saved results back instead of recomputing
them (replay). That matters most for the plan: it is a model call, and asking
twice gives two different answers (simulated below).

Modelling choice, stated so it is not a surprise: every attempt that runs the
push names its own head branch (agent/issue-42-a1, then -a2). Without replay
the agent does not remember the last attempt's name. With replay it does, so a
durable re-run opens its second pull request from the SAME branch; the lab's
outside world does not refuse that, and nothing here depends on a host that
would. run/world.jsonl is the outside world:
one row per outward effect that really happened, written the moment it happens
— before the crash, before any ledger write.

This is a simulator. Nothing here calls GitHub or a model: each step sleeps
for its work and prints the call a real agent would make. The outside world is
run/world.jsonl. What is real is the crash (a SIGKILL from outside, see
crash.py) and the counting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from crashpoint import crash_here

HERE = Path(__file__).resolve().parent
RUN = HERE / "run"
LEDGER = RUN / "ledger.jsonl"
JOURNAL = RUN / "journal.jsonl"
EXEC_LOG = RUN / "exec_log.jsonl"
# A suppressed write is a decision the process LIVED to make, so it can be
# recorded. A crashed one cannot — which is the whole asymmetry this lab
# measures: subtract both from the execution count and what remains is the
# effect that happened in the world with nothing on disk saying so.
SUPPRESSED = RUN / "suppressed.jsonl"
# The outside world: what exists on the OTHER side of every outward action.
# Nothing in this process reads it except the reconciled mode, which asks it.
WORLD = RUN / "world.jsonl"
# A decision the process lived to make: it found the effect already there.
ADOPTED = RUN / "adopted.jsonl"

JOB_ID = "job-7f3a"          # the same job, re-run — not a new job

# (node id, what it does, seconds of work, (effect kind, reaches outside?))
# `outward` effects are the ones a duplicate actually hurts: they happened to
# somebody else's system, and no amount of local cleanup takes them back.
NODES: list[tuple[str, str, float, tuple[str, bool]]] = [
    ("n1", "read_issue",    0.30, ("read", False)),
    ("n2", "plan_change",   0.30, ("model_call", True)),
    ("n3", "push_branch",   0.30, ("push", True)),
    ("n4", "open_pr",       0.30, ("pull_request", True)),   # <- the crash lands here
    ("n5", "post_comment",  0.30, ("comment", True)),
    ("n6", "run_tests",     0.30, ("local_run", False)),
    ("n7", "update_status", 0.30, ("write", False)),
]


# A model asked the same question twice gives two different answers. Simulated
# by attempt number, so the lab stays deterministic run to run.
PLANS = ["fix the cookie SameSite flag in auth.py", "patch the session check in login.py"]


def produce(node: str, results: dict, attempt: int) -> str:
    """What this node hands to the nodes after it."""
    if node == "n1":
        return "Login fails on Safari"
    if node == "n2":
        return PLANS[(attempt - 1) % len(PLANS)]
    if node == "n3":
        return head_branch(attempt)
    if node == "n4":
        n = 101 + sum(1 for r in read_jsonl(WORLD) if r["op"] == "pull_request")
        return f"PR #{n} on {results['n3']}"
    if node == "n5":
        return f"commented: opened {results['n4'].split(' on ')[0]}"
    return {"n6": "tests passed", "n7": "status: in review"}[node]


# The call a real agent would make for each step: what the log line shows.
def call(node: str, results: dict) -> str:
    r = results[node]
    if node == "n1":
        return f'gh issue view 42  -> "{r}"'
    if node == "n2":
        return f"model call  -> plan: {r}"
    if node == "n3":
        return f"git push origin {r}"
    if node == "n4":
        return f"gh pr create --head {results['n3']}  -> {r.split(' on ')[0]}"
    if node == "n5":
        return f"gh pr comment {r.split('opened ')[1]}  -> posted"
    if node == "n6":
        return "pytest -q  -> 12 passed"
    return "gh issue edit 42 --add-label in-review"


def idem_key(node: str) -> str:
    """Stable across attempts: same job, same node, same key."""
    return hashlib.sha256(f"{JOB_ID}:{node}".encode()).hexdigest()[:12]


def head_branch(attempt: int) -> str:
    """Each attempt names its own branch — see the modelling choice above."""
    return f"agent/issue-42-a{attempt}"


def effect_ref(op: str, node: str, attempt: int, results: dict) -> str:
    """What a lookup on the outside world would search for."""
    if op == "push":
        return head_branch(attempt)
    if op == "pull_request":
        return results["n3"]            # the branch this run actually has
    return f"{op}:{node}"


def append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def completed_nodes() -> set[str]:
    return {r["node"] for r in read_jsonl(JOURNAL) if r.get("status") == "done"}


def saved_results() -> dict[str, str]:
    return {r["node"]: r["result"] for r in read_jsonl(JOURNAL) if r.get("status") == "done"}


def ledger_keys() -> set[str]:
    return {r["idem_key"] for r in read_jsonl(LEDGER)}


def in_doubt() -> dict[str, dict]:
    """Nodes with an intent in the journal and no result: started, never recorded."""
    done = completed_nodes()
    return {r["node"]: r for r in read_jsonl(JOURNAL)
            if r.get("status") == "intent" and r["node"] not in done}


def world_find(op: str, ref: str) -> dict | None:
    return next((r for r in read_jsonl(WORLD) if r["op"] == op and r["ref"] == ref), None)


def do_work(node: str, secs: float, op: str, outward: bool, suppress: bool,
            attempt: int, results: dict) -> str:
    """The work — and, unless suppressed, its effect on the outside world."""
    time.sleep(secs)
    result = produce(node, results, attempt)
    if outward and not suppress:
        append(WORLD, {"job": JOB_ID, "node": node, "op": op, "result": result,
                       "ref": effect_ref(op, node, attempt, results), "attempt": attempt})
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=["naive", "idempotent", "durable", "reconciled"], required=True)
    ap.add_argument("--crash-at", type=int, default=0,
                    help="node index (1-based) to die inside, after its work, before its write")
    ap.add_argument("--attempt", type=int, default=1)
    args = ap.parse_args()

    RUN.mkdir(parents=True, exist_ok=True)

    skip = completed_nodes() if args.mode in ("durable", "reconciled") else set()
    results = saved_results() if args.mode in ("durable", "reconciled") else {}
    seen = ledger_keys() if args.mode in ("idempotent", "durable", "reconciled") else set()
    doubt = in_doubt() if args.mode == "reconciled" else {}

    t0 = time.perf_counter()
    executed = 0

    for i, (node, work, secs, effect) in enumerate(NODES, start=1):
        op, outward = effect
        if node in skip:
            print(f"  [{args.mode}] {node} {work:<15} SKIP (journal says done)  "
                  f"-> replayed: {results[node]}")
            continue

        # Started last time, never recorded. Do not guess — ask the outside world.
        if node in doubt:
            intent = doubt[node]
            found = world_find(intent["op"], intent["ref"])
            if found:
                results[node] = found["result"]
                append(ADOPTED, {"node": node, "op": intent["op"], "ref": intent["ref"],
                                 "attempt": args.attempt})
                append(LEDGER, {"job": JOB_ID, "node": node, "op": op, "outward": outward,
                                "idem_key": idem_key(node), "attempt": args.attempt})
                append(JOURNAL, {"node": node, "status": "done", "attempt": args.attempt,
                                 "result": results[node]})
                print(f"  [{args.mode}] {node} {work:<15} in doubt: "
                      f"world has {intent['ref']} -> adopted")
                continue
            print(f"  [{args.mode}] {node} {work:<15} in doubt: "
                  f"world lacks {intent['ref']} -> doing it")

        if args.mode == "reconciled" and outward:
            append(JOURNAL, {"node": node, "status": "intent", "op": op,
                             "ref": effect_ref(op, node, args.attempt, results),
                             "attempt": args.attempt})

        key = idem_key(node)
        suppress = key in seen
        results[node] = do_work(node, secs, op, outward, suppress, args.attempt, results)
        executed += 1
        append(EXEC_LOG, {"attempt": args.attempt, "mode": args.mode,
                          "node": node, "work_s": secs, "ts": time.time()})

        if i == args.crash_at:
            print(f"  [{args.mode}] {node} {work:<15} {call(node, results)}")
            crash_here()                      # killed -9 from outside: no flush, no cleanup

        if suppress:
            append(SUPPRESSED, {"node": node, "idem_key": key, "attempt": args.attempt})
            print(f"  [{args.mode}] {node} {work:<15} work redone, effect suppressed "
                  f"(idem {key})")
        else:
            append(LEDGER, {"job": JOB_ID, "node": node, "op": op,
                            "outward": outward, "idem_key": key,
                            "attempt": args.attempt})
            seen.add(key)
            print(f"  [{args.mode}] {node} {work:<15} {call(node, results)}")

        if args.mode in ("durable", "reconciled"):
            append(JOURNAL, {"node": node, "status": "done", "attempt": args.attempt,
                             "result": results[node]})

    elapsed = time.perf_counter() - t0
    append(RUN / "attempts.jsonl", {"attempt": args.attempt, "mode": args.mode,
                                    "executed": executed, "elapsed_s": round(elapsed, 3),
                                    "outcome": "complete"})
    print(f"  [{args.mode}] complete — {executed} node(s) executed "
          f"in {elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
