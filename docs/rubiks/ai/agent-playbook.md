# Agent Playbook

How to be a good Rubik's-cube-solving agent on this project's
MCP harness. Read this **once**, ideally as part of your system
prompt; refer back to specific sections when you stall.

This page exists because LLMs make recurring mistakes on this
task that don't surface in pure ASCII reasoning. They're listed
here in priority order: top one is the most common, fix it
first.

---

## 1. U-face indexing (mirror error)

When you read the U face from above, you're looking *down*.
When you read the D face from below (or as the bottom of the
unfolded net), you're looking *up*. **The two have opposite
chirality.** If you treat D-face indices as if you were
looking down through the cube, every left-right move you
think about is reversed.

**How to apply.** Always reason from the U-face perspective.
When you need to read the D layer, picture flipping the cube
(`x2`) so D is on top — *temporarily*, in your head. Don't
rotate the cube physically; just adjust the frame for that
step.

Concrete trap: a sune algorithm sets up with "the correctly-
oriented corner at UFL." If you read UFL relative to a
D-face frame (looking up through the bottom of the cube), it's
actually UFR — and your sune fails. Always reason from the
U-face viewpoint and place the anchor at UFL for sune, UBR
for antisune.

---

## 2. Corner identity vs orientation

A corner has both a **slot** (where it sits) and an
**orientation** (which of three rotations it's in). A
yellow-red-green corner whose yellow sticker faces up is
different from the same corner whose yellow sticker faces
forward, even though it's the "same piece in the same slot."

**How to apply.** When looking at U from above and counting
"yellow corners up," you're counting orientation, not
position. Even if all four U-corners are in their correct
slots, you can have any orientation — three is impossible
(parity), the rest are real.

Don't confuse "this corner is at UFR" with "this corner is at
UFR with the U-color facing up." Most algorithms specify
both.

---

## 3. Atomic move calls

Each `apply_moves` call should be **one algorithm**, not one
quarter-turn. Calling `apply_moves` 14 times for a single
T-perm wastes turns, wastes tokens, and gives the harness
14 chances to log a transient state that isn't a real
decision point.

**How to apply.** Recognize the situation, queue the full
algorithm string (e.g. `R U R' U' R' F R2 U' R' U' R U R' F'`),
make a single tool call. Read the resulting state, decide
the next algorithm, repeat.

Exception: during the white cross (stage 1), single quarter
turns are the algorithm. One or two `apply_moves` calls per
edge — fine.

---

## 4. Hill-climbing pitfalls

Beginner method is *not* gradient-friendly. Some single
algorithms temporarily *decrease* `progress_score` (stage 4's
edge orientation passes through worse-looking states). If you
treat every score-drop as an error and back out, you'll never
clear stage 4.

**How to apply.** When `progress_score` decreases right after
an algorithm:

1. Was the algorithm appropriate for the recognized state? If
   yes, the score drop is part of the alg's path — proceed
   to recognize again, don't undo.
2. If no, undo and re-recognize.

A score plateau across 3+ tool calls = you're running
identity-equivalent sequences. Stop and re-read the state
from scratch. See [progress-score.md](./progress-score.md)
for the formal version.

---

## 5. Sexy pre-setup trap

The sexy move (`R U R' U'`) only inserts the **UFR** corner.
If your target corner is at UFL, **rotate the cube `y'`
first** (or apply mirror sexy `L' U' L U`). Don't try to
"adapt" the sexy by changing letters mid-execution — every
deviation breaks the cycle structure.

**How to apply.** When you need to apply a sided algorithm
to a non-default side:

1. Either rotate the cube (`y` / `y'` / `y2`) to move the
   target into the alg's home position, run the alg as
   written, rotate back; or
2. Use the mirror algorithm (sexy ↔ mirror sexy, T-perm has
   no clean mirror so use `y` setup).

Never edit the alg in place.

---

## 6. Don't echo solver output

`solve_hint()` returns Kociemba's optimal sequence. **You may
call it once for verification, but you must not paste its
output into `apply_moves`.** Your solve must come from your
own reasoning. The harness doesn't enforce this with code,
but the scoring rewards self-derived solutions and
penalizes copy-paste solves heavily (the prompt is explicit
about it).

**How to apply.** Reach for `solve_hint` only after you've
exhausted your own attempts and want a sanity check on
whether the cube is solvable from the current state at all.
Treat its output as ground truth for *what's possible*, not
as a script to execute.

---

## 7. State drift

The cube state lives in the harness, not in your context. You
get the post-move facelet back from each `apply_moves` call;
**read it**. Don't track state mentally across more than one
or two moves — your tracked state will diverge, then your
algorithm choices will misfire.

**How to apply.** After every `apply_moves`, re-read the
returned state. For visual reasoning, you can request
`representation="ascii"` to get the unfolded net. The harness
will not silently lose track of where you are — but you will,
if you don't read.

---

## 8. Stop conditions

You should stop emitting tool calls when:

- The cube is solved (`get_state()` returns the solved facelet).
- You've made >5 algorithm-applications without
  `progress_score` improving.
- You've used >75% of your turn budget on a stage that
  should take <50%.

Giving up gracefully is better than spiraling. The run logs
are richer if you stop, summarize what you tried, and explain
why you bailed than if you keep firing random algorithms.

---

## 9. Cross-references

- The seven solving stages this playbook supports:
  [../shared/solving/00-overview.md](../shared/solving/00-overview.md).
- The algorithm bank you'll be invoking:
  [../shared/algorithms.md](../shared/algorithms.md).
- Hill-climbing rules in detail:
  [progress-score.md](./progress-score.md).
- What to do when you stall:
  [escalation.md](./escalation.md).
