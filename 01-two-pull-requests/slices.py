#!/usr/bin/env python3.11
"""Send back the part, or send back the whole change — the same failure, counted both ways.

The agent's change touches four parts of the code. Each part is tested, and one
fails. The agent's check loop sends the failure back and tries again, lap after
lap, until every part is green or it hits --max-laps (default 5). The question is
what goes back on each lap.

  --return batch   the whole change goes back; all four parts are redone and all
                   four tested again, every lap.
  --return unit    only the failing part goes back, with a scope line; parts
                   that passed are never touched.

What is exact here: laps, parts redone, test runs, passing parts rewritten.
Those are counts, not estimates.

What is modeled here: --redo-fail-rate, the chance that re-testing a redone-but-
already-correct part now fails: because the redo broke something (a model asked
again writes different code), or because the test is flaky. The parts here are
stand-ins, not real code, so the lab cannot know which redone part would break;
it rolls a seeded die instead. Real systems have that number; this reproduction
cannot measure yours, so it states it (default 0.25, seeded, so the run is
repeatable) rather than pretending it is zero.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

RUN = Path(__file__).resolve().parent / "run"
SLICES = ["helpers", "database", "login", "commands"]
BROKEN = "login"             # fails its test on lap 1
MAX_LAPS = 5                 # the loop gives up here, like a real retry budget


def port(name: str, attempt: int) -> str:
    """Produce this part's output. A rewrite is a different output, not a better one."""
    return hashlib.sha256(f"{name}:v{attempt}".encode()).hexdigest()[:10]


def check(name: str, attempt: int, rng: random.Random, fail_rate: float) -> tuple[bool, str]:
    if name == BROKEN and attempt == 1:
        return False, "test_auth_redirect failed: expected 302, got 200"
    if attempt > 1 and rng.random() < fail_rate:
        return False, "failed on re-test after the redo"
    return True, ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--return", dest="ret", choices=["batch", "unit"], required=True)
    ap.add_argument("--redo-fail-rate", type=float, default=0.25)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--max-laps", type=int, default=MAX_LAPS)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    RUN.mkdir(parents=True, exist_ok=True)

    redone = verifications = changed = collateral = 0
    outputs: dict[str, str] = {}
    green: dict[str, bool] = {}
    verdicts: list[dict] = []
    lap = 0

    def run_lap(parts: list[str], scope: str) -> list[str]:
        nonlocal redone, verifications, changed, collateral
        cells = []
        for s in parts:
            was_green = green.get(s)
            before = outputs.get(s)
            outputs[s] = port(s, lap)
            if lap > 1:
                redone += 1
                if was_green and outputs[s] != before:
                    changed += 1
            ok, reason = check(s, lap, rng, args.redo_fail_rate)
            verifications += 1
            if not ok and was_green:
                collateral += 1
            green[s] = ok
            # The scope line is the field the whole return path turns on, so the
            # record has to carry it: a verdict that teaches scope on the slide
            # and omits it in the JSON is a lesson the lab contradicts on screen.
            verdicts.append({"attempt": lap, "unit": s, "verdict": "green" if ok else "red",
                             "reason": reason, "evidence": "" if ok else f"{s}/auth.py:88",
                             "scope": scope if lap > 1 else
                                      ("" if ok else f"fix {s} only, do not touch other parts"),
                             "output": outputs[s]})
            mark = "green" if ok else ("RED (new)" if was_green else "RED")
            cells.append(f"{s} {mark}")
        print(f"  lap {lap}  " + " · ".join(cells))
        return [s for s in SLICES if not green[s]]

    # ── lap 1: write everything, test everything
    lap = 1
    failed = run_lap(SLICES, "")
    if not failed:
        print("  nothing failed — nothing to send back")
        return 0
    first = failed[0]
    print(f"\n  send back: {'the whole change, every lap (no scope line)' if args.ret == 'batch' else 'only what failed, with a scope line'}")

    # ── the loop: send back, redo, re-test, until everything is green
    while failed and lap < args.max_laps:
        lap += 1
        parts = SLICES if args.ret == "batch" else failed
        scope = ("(none — whole change returned)" if args.ret == "batch"
                 else f"fix {' and '.join(failed)} only, do not touch other parts")
        failed = run_lap(parts, scope)

    (RUN / f"verdicts_{args.ret}.json").write_text(json.dumps(verdicts, indent=2))

    print(f"\n  laps                     {lap}{'' if not failed else f'   (stopped at the cap, still red: {len(failed)})'}")
    print(f"  parts redone             {redone}")
    print(f"  test runs, in all        {verifications}")
    print(f"  passing parts rewritten  {changed}   (different output, nothing was wrong)")
    print(f"  new reds                 {collateral}   (parts that were green, broken by a redo)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
