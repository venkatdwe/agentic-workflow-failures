#!/usr/bin/env python3.11
"""Count what the crash cost. Reads run/ — computes nothing it cannot see.

  node executions     rows in exec_log.jsonl (every execution, repeats included)
  ledger rows         rows in ledger.jsonl
  duplicate rows      ledger rows sharing an idempotency key
  duplicated outward  duplicate rows for steps that reach outside the process
  UNRECORDED outward  executions minus ledger rows minus suppressed writes — an
                      effect that happened in the world with nothing on disk
                      saying so. This is the second pull request: the step ran,
                      the PR exists, and the crash landed before the write.
  PRs in the world    pull requests that really exist on the outside, read from
                      world.jsonl — the count the ledger cannot give you, because
                      the ledger only knows what this process wrote down
  adopted from world  steps that found their effect already there and recorded it
                      instead of doing it again (reconciled mode only)
  wasted work         seconds re-executing nodes that had already completed
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

RUN = Path(__file__).resolve().parent / "run"


def read(name: str) -> list[dict]:
    p = RUN / name
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def main() -> int:
    execs = read("exec_log.jsonl")
    ledger = read("ledger.jsonl")
    attempts = read("attempts.jsonl")
    suppressed = read("suppressed.jsonl")
    world = read("world.jsonl")
    adopted = read("adopted.jsonl")

    if not execs:
        print("nothing to verify — run a mode first (just lab-01-naive)")
        return 1

    mode = execs[0]["mode"]
    by_node = Counter(r["node"] for r in execs)
    repeats = {n: c for n, c in by_node.items() if c > 1}
    wasted = sum(r["work_s"] for r in execs if r["attempt"] > 1
                 and by_node[r["node"]] > 1)

    keys = Counter(r["idem_key"] for r in ledger)
    dup_keys = {k for k, c in keys.items() if c > 1}
    dup_rows = [r for r in ledger if r["idem_key"] in dup_keys]
    damage = len(dup_rows) - len(dup_keys)          # one of each set is legitimate
    dup_outward = sum(1 for r in dup_rows if r.get("outward")) - \
        len({r["idem_key"] for r in dup_rows if r.get("outward")})

    # An outward effect with no row: the node executed more times than it wrote.
    ledger_by_node = Counter(r["node"] for r in ledger)
    outward_nodes = {r["node"] for r in ledger if r.get("outward")}
    # executions the process survived are all accounted for: each one either
    # wrote a row or recorded that it deliberately did not. What is left over
    # is the execution that died between doing the thing and writing it down.
    supp_by_node = Counter(r["node"] for r in suppressed)
    unrecorded = {n: by_node[n] - ledger_by_node.get(n, 0) - supp_by_node.get(n, 0)
                  for n in by_node if n in outward_nodes}
    unrecorded = {n: c for n, c in unrecorded.items() if c > 0}

    total_elapsed = sum(a["elapsed_s"] for a in attempts)

    print(f"mode                 {mode}")
    print(f"node executions      {len(execs)}   (7 nodes in the pipeline)")
    print(f"nodes run twice      {len(repeats)}   {sorted(repeats) if repeats else ''}")
    print(f"ledger rows          {len(ledger)}")
    print(f"duplicate rows       {damage}")
    print(f"duplicated outward   {dup_outward}   (a second push, a second model call)")
    print(f"UNRECORDED outward   {sum(unrecorded.values())}   "
          f"{sorted(unrecorded) if unrecorded else ''}"
          + ("   <- happened, nothing on disk knows" if unrecorded else ""))
    prs = [r for r in world if r["op"] == "pull_request"]
    print(f"PRs in the world     {len(prs)}"
          + (f"   <- one issue, {len(prs)} pull requests" if len(prs) > 1 else ""))
    print(f"adopted from world   {len(adopted)}")
    print(f"work redone          {wasted:.2f}s")
    print(f"wall clock (complete attempts)  {total_elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
