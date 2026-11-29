"""Your turn: make one step safe to run twice.

A signup agent runs one step, `welcome`, for a new customer. It does two things
outside the process:

  1. charges the first month through a payment provider. Like Stripe, the
     provider accepts an idempotency key: send the same key twice and it
     returns the first charge instead of making a second one.
  2. posts a welcome message to a chat service. Like most chat and email APIs,
     it takes no key. But you can search what is already posted.

`just lab-01-yourturn` runs the step, kills it with kill -9 right after both
effects land and before the step records that it finished, runs it again, and
then counts charges and messages. As shipped, it fails: two charges, two
messages. Fix the two TODOs in `welcome()` until it prints PASS twice.

Like the main lab, this is a simulator: the provider and the chat service are
files in run/yourturn/. The crash and the check are real.
"""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path

from crashpoint import crash_here

RUN = Path(__file__).resolve().parent / "run" / "yourturn"
CHARGES = RUN / "provider_charges.jsonl"   # the payment provider's side
MESSAGES = RUN / "chat_messages.jsonl"     # the chat service's side
NOTES = RUN / "notes.jsonl"                # your own records

JOB_ID = "signup-0193"                     # the same job, re-run after the crash
CUSTOMER = "cus_ada"
CHANNEL = "#new-customers"


# ── the outside world (do not change) ─────────────────────────────────────────
def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _append(path: Path, row: dict) -> None:
    RUN.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def provider_charge(customer: str, amount: int, idempotency_key: str) -> dict:
    """Charge a customer. A repeated key returns the first charge, no new one."""
    for c in _read(CHARGES):
        if c["idempotency_key"] == idempotency_key:
            return c
    charge = {"id": f"ch_{len(_read(CHARGES)) + 1:03d}", "customer": customer,
              "amount": amount, "idempotency_key": idempotency_key}
    _append(CHARGES, charge)
    return charge


def chat_post(channel: str, text: str) -> dict:
    """Post a message. No key: every call posts a new one."""
    msg = {"id": f"m_{len(_read(MESSAGES)) + 1:03d}", "channel": channel, "text": text}
    _append(MESSAGES, msg)
    return msg


def chat_search(channel: str, contains: str) -> list[dict]:
    """Messages already in the channel whose text contains `contains`."""
    return [m for m in _read(MESSAGES) if m["channel"] == channel and contains in m["text"]]


# ── the step: your code ───────────────────────────────────────────────────────
def welcome(attempt: int, crash: bool) -> None:
    # TODO 1: this key is new on every attempt, so after a crash the provider
    # sees a brand-new request and charges again. Build a key that is the same
    # on every attempt of this job and this step.
    key = uuid.uuid4().hex
    charge = provider_charge(CUSTOMER, 2000, idempotency_key=key)
    print(f"  attempt {attempt}: charged {CUSTOMER}  -> {charge['id']}")

    # TODO 2: the chat service takes no key, so a retry posts again. Before
    # posting, ask the chat service whether this job's message is already
    # there, and skip the post if it is. (Hint: put the job ID in the text.)
    msg = chat_post(CHANNEL, "Welcome aboard, Ada!")
    print(f"  attempt {attempt}: posted to {CHANNEL}  -> {msg['id']}")

    if crash:
        crash_here()            # both effects landed; nothing below runs
    _append(NOTES, {"job": JOB_ID, "step": "welcome", "status": "done", "attempt": attempt})


# ── the check (do not change) ─────────────────────────────────────────────────
def check() -> int:
    charges = [c for c in _read(CHARGES) if c["customer"] == CUSTOMER]
    messages = [m for m in _read(MESSAGES) if m["channel"] == CHANNEL]
    ok = True
    for what, n in (("charges", len(charges)), ("welcome messages", len(messages))):
        mark = "PASS" if n == 1 else "FAIL"
        ok &= n == 1
        print(f"  {mark}  {what:<17} {n}   (want 1)")
    if ok:
        print("\n  Both effects happened once, crash and all. Compare your fix with the")
        print("  answer at the end of EXERCISE.md.")
    else:
        print("\n  Not yet, and that's expected the first time. Open your_turn.py, fix")
        print("  TODO 1 and TODO 2 in welcome(), then run: just lab-01-yourturn")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--attempt", type=int, default=1)
    ap.add_argument("--crash", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    welcome(args.attempt, args.crash)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
