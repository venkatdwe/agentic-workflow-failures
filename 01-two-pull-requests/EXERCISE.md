# Exercise: Predict, Then Measure

Answer all three from the concepts before running anything. Then run
`just lab-01` and check yourself against `verify.py`.

---

## Questions

**1. Move the crash.**
Run the naive recipe with the crash at node six (`run_tests`) instead of node
four: `just lab-01-naive 6`. Before you run it: how many pull requests end up
in the world?

**2. The same crash, durable.**
Now `just lab-01-durable 6`. Does anything that matters still happen twice?
Why is a crash in node six different from a crash in node four?

**3. Structural waste vs bad luck.**
Run `just lab-01-return --redo-fail-rate 0`, so re-verifying a correct unit can
never go red. The new reds disappear and the loop settles on lap 2. When you send back the whole
change, how many parts are still redone, how many test runs does it still cost,
and why are those two numbers structural?

---

## Solution

**1.** **Two.** Node four finished and recorded its pull request in the first
attempt, and the naive re-run starts from the top, so it opens another one.
Measured: 13 node executions, nodes 1 to 6 run twice, 4 duplicated outward
effects, 2 pull requests in the world.

**2.** **No.** Node six still runs twice (8 executions, `n6` twice, 0.30s of
work redone), but running tests reaches nothing outside the process.
Measured: 0 duplicated outward effects, 0 unrecorded outward effects, 1 pull
request. At-least-once per node is still the floor; it only costs you
something when the node that runs twice has an outward effect. That is why
node four, which opens the pull request, is where the second one comes from.

**3.** Still **4 parts redone and 8 test runs** (4 on lap 1, 4 on lap 2),
versus **1 and 5** when only login goes back. Both numbers follow
from the size of the returned set alone — no variance involved. The `--redo-fail-rate`
reds are what makes batch returns *feel* broken; the re-execution and
test-run counts are what make them *expensive*, every single time. Also
worth reading off the run: 3 passing parts came back with a different output
hash. Different, not better — nothing was wrong with them.
