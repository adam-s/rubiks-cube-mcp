# Escalation

When single-turn moves stall, switch to compound algorithms.
This page is the trigger function: read it, recognize when
you're stuck, pick the right level of escalation, proceed.

---

## 1. Levels of escalation

There are three move categories, in increasing power and cost:

| Level | Tool                         | When to use                                |
|-------|------------------------------|--------------------------------------------|
| 1     | Single quarter turn (`U`, `R`, etc.) | Stage 1 (white cross). Any stage where the next correct move is obvious. |
| 2     | Half turn (`R2`) or short conjugate (`F2`, `R' D' R D`) | Mid-stage transitions. Lifting a piece out of a slot. |
| 3     | Full algorithm (sexy, sune, T-perm, …) | Stages 2–7 main work. Recognized pattern → known algorithm. |

**Default level for each stage:**

- Stage 1: level 1.
- Stage 2: level 3 (sexy or mirror sexy per corner).
- Stage 3: level 3 (right/left middle insert).
- Stage 4: level 3 (`F R U R' U' F'`).
- Stage 5: level 3 (sune, antisune).
- Stage 6/7: level 3 (T-perm, Y-perm).

If you find yourself trying level 1 in stages 2–7, you're
under-escalating. Single turns can't orient a corner; only
algorithms can.

---

## 2. Stall signals

You're stalled if any of these hold across the last 3 tool
calls:

- `progress_score` unchanged after 3+ moves.
- `progress_score` oscillating in a 2-3 step cycle (move +,
  move -, move + …) — you're undoing your own work.
- The same `apply_moves` argument was repeated, returning the
  same post-state.
- The cube state passed through the same facelet >2 times.

When any of these triggers: **stop, re-read the full ASCII
state, identify which stage you're in, choose the algorithm
for that stage's recognition.**

---

## 3. The escalation procedure

Step by step:

### 3a. Establish the current stage

Look at:

```
get_state(representation="ascii")
```

Then check, in order:

1. Is the D face all U-color (white)? If not → stage 1 or 2.
2. Are bottom side rows correct? If not → finish stage 1.
3. Are bottom *two* rows correct (D + middle of side)?
   If not → stage 3.
4. Is the U face's edge-cross yellow? If not → stage 4.
5. Is the U face fully yellow? If not → stage 5.
6. Are the U-layer pieces in the right slots? If not → stage 6/7.

Whichever stage fails first is where you are. Don't try to
skip ahead.

### 3b. Select the stage's algorithm

Look up the algorithm for that stage at
[../shared/algorithms.md](../shared/algorithms.md). Recognize
the *case* (e.g., dot vs L vs line in stage 4) per the stage's
solving page.

### 3c. Apply once

One `apply_moves` call with the full algorithm string.

### 3d. Re-recognize

Don't queue a second algorithm without re-reading the state.
Even when you "expect" the cube to be one move from solved, a
single mis-recognition loops you.

---

## 4. The "I cannot tell which case" failure

Sometimes you genuinely can't recognize the case. The honest
moves:

1. **Apply any stage-appropriate algorithm.** It's almost
   always cheaper to break the configuration into a recognized
   sub-case than to stare at it. E.g., in stage 5, run sune
   from any orientation; whatever you land in (case A → B → C
   → solved) is a sequence that progresses.

2. **Use `progress_score` as a tiebreaker.** If running an
   algorithm decreases the score and another increases it,
   the increase is almost always the right path.

3. **Don't run `solve_hint`.** That's exiting the task, not
   playing it. See
   [agent-playbook.md §6](./agent-playbook.md#6-dont-echo-solver-output).

---

## 5. Local minima

Some configurations are genuinely **local maxima** of
`progress_score` — the next correct algorithm temporarily
*decreases* the score before the score recovers higher.

**Examples.**

- **Stage 4 dot case.** Running `F R U R' U' F'` from a dot
  state yields an L-state, which has 2 yellows on the cross
  but disturbs more side stickers — overall score sometimes
  *drops* by a point. Then the second run brings it to the
  line state (4 yellows on cross, more side disturbance).
  Then the third run is finally a big improvement to the cross.
  Don't bail on F-conjugate during stage 4 if score drops.

- **Stage 5 case C → B.** A sune from case C drops you to
  case B. Score might tick down because of side-sticker churn
  before the next sune lifts everything.

**Heuristic:** if you're applying a *known correct* algorithm
for a *correctly recognized* case, ignore one cycle of score
drop. If two consecutive applications fail to net-improve,
re-recognize.

---

## 6. When to give up

After:

- 5+ failed algorithm applications in one stage, or
- 75% of your turn budget consumed without reaching
  `progress_score` ≥ 0.85, or
- A facelet state that seems unreachable (you suspect the
  cube is in an invalid configuration — but the harness
  guarantees this can't happen unless tools are misbehaving).

Stop. Emit a final "I am stuck because X" turn that summarizes
which stage and what you tried. The run is more useful as a
data point with reasoning than as 100 random algorithm
applications.

---

## 7. Cross-references

- Hill-climbing semantics (formal): [progress-score.md](./progress-score.md)
- Failure modes: [agent-playbook.md](./agent-playbook.md)
- Stage-by-stage flow: [../shared/solving/00-overview.md](../shared/solving/00-overview.md)
