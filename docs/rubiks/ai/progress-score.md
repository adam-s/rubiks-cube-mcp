# Progress Score

How `progress_score` is computed, what good values look like at
each stage, and how to use it to drive search.

---

## 1. What it measures

`progress_score` is the fraction of the cube's 54 stickers
that are in their correct face — i.e., the count of stickers
matching their face's center color, divided by 54.

```
solved cube:    progress_score = 1.0
fully scrambled: progress_score ≈ 0.20–0.35  (random)
```

It's a stickered measure, not a piece-aware one. A correctly
positioned but mis-oriented corner contributes 1 of its 3
stickers to the score (the one that happens to face its center).
This is why orientation algorithms can sometimes *decrease*
the score temporarily — you're shuffling 3 stickers out of
matching faces to get them all matching simultaneously after
the alg completes.

The score is a **heuristic, not a metric**. It correlates with
"closer to solved" but doesn't define it. The solved state has
score 1.0; a state with score 0.9 might be 14 moves from
solved.

---

## 2. Expected scores at each stage

Approximate, after a clean execution:

| Stage just completed       | `progress_score` |
|----------------------------|------------------|
| Scramble (stage 0)         | 0.20 – 0.35      |
| Stage 1: white cross       | ~0.30            |
| Stage 2: white corners     | ~0.50            |
| Stage 3: middle edges      | 0.65 – 0.70      |
| Stage 4: yellow cross      | ~0.75            |
| Stage 5: yellow corners    | ~0.85            |
| Stage 6/7: solved          | 1.00             |

If your score during stage 3 is sitting at 0.45, you haven't
finished stage 2 — back up.

---

## 3. Hill-climbing rules

The two primary rules:

### 3a. Score increases → proceed

If applying an algorithm increases the score, the new state is
strictly closer to solved (in the sticker-counting sense). Keep
that algorithm's output, recognize the new state, choose the
next algorithm.

### 3b. Score plateaus or decreases → re-recognize

If the score is unchanged or lower, do not queue another
move yet. Re-read the full ASCII state and ask:

1. **Was the previous algorithm appropriate for the recognized
   case?** Common error: ran sune when the case was antisune.
2. **Did I run an algorithm whose effect *includes* a
   transient score drop?** Some algorithms shuffle stickers
   through worse-looking states before improving. Common
   examples are in [escalation.md §5](./escalation.md#5-local-minima).
3. **Am I in a different stage than I think?** If your stage 4
   alg produces no change, you might be in stage 5 already.

---

## 4. When score plateaus signal a real problem

Three consecutive identity-equivalent states usually mean:

- **Wrong algorithm for the case.** You're running sune on a
  cube that needs T-perm.
- **State drift.** You're tracking the cube in your head and
  it's diverged from reality. Re-read.
- **Genuinely stuck.** Some scrambles + algorithm-application
  orderings get you into a configuration only solvable via a
  level you haven't escalated to. See
  [escalation.md](./escalation.md).

Don't keep running the same algorithm hoping for a different
result.

---

## 5. Score deltas you should expect per algorithm

Rough deltas per single application of a clean stage-appropriate
algorithm:

| Algorithm                     | Typical Δ score |
|-------------------------------|-----------------|
| `F2` / `R2` / `L2` / `B2` (cross) | +0.02 to +0.04  |
| Sexy / mirror sexy (white corner) | +0.04 to +0.06  |
| Middle edge insert (right/left)   | +0.04 to +0.06  |
| `F R U R' U' F'` (yellow cross step) | -0.02 to +0.06 |
| Sune / antisune                   | -0.02 to +0.10  |
| T-perm / Y-perm                   | +0.05 to +0.15  |

Negative-Δ entries are real. Only the cross-building
algorithms are reliably monotone.

---

## 6. Score as a tiebreaker, not a gate

The harness does not gate moves on score. You can run any
sequence; the score is a signal *for you* to pick the next one.

When you have multiple plausible algorithms (e.g., "sune from
this orientation" vs "sune from another orientation"), trying
both and comparing ΔScore is reasonable. **But:** prefer the
algorithm dictated by the recognized case, even if score
analysis doesn't strongly favor it. Recognition is more
trustworthy than score-based guessing.

---

## 7. The "low-score-late-stage" anti-pattern

You finished stage 5 (full yellow on top) but `progress_score`
is only 0.78. Suspicious. Possible causes:

- **You set up the cube with white on top (instead of D).** All
  your "yellow" reasoning was actually for the U center being
  yellow, but the bottom layer was supposed to be white. Flip
  the cube and re-read.
- **Stage 5 finished but stage 4 wasn't actually done.** Two
  yellow edges are still flipped. Score drops on stage-5 alg
  applications because they re-disturbed the yellow edges
  beneath the corner-orient noise. Re-do stage 4.

The score is a sanity check that catches stage misalignment.
Use it.

---

## 8. Cross-references

- Stage-by-stage expected end state:
  [../shared/solving/00-overview.md](../shared/solving/00-overview.md)
- Failure-mode field guide: [agent-playbook.md](./agent-playbook.md)
- Stall recovery: [escalation.md](./escalation.md)
