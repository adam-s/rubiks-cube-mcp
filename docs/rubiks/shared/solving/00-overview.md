# Solving — Overview

The beginner method (a.k.a. layer-by-layer, LBL) used throughout
this project's solver prompts. Optimal-ish move counts are
~50–80 turns for an arbitrary scramble — heavier than CFOP or
Roux, but with a tiny algorithm vocabulary that any agent (or
human) can hold in working memory.

Every later doc in `solving/` walks one stage; this page is the
table of contents and the rules of the game.

---

## 1. The seven stages

In order. Each stage's "done" state is the precondition for the
next.

| Stage                                     | What's done                                            |
|-------------------------------------------|--------------------------------------------------------|
| 1. [White cross](./01-white-cross.md)      | Four white edges in the D layer, side-colors matching their centers |
| 2. [White corners](./02-white-corners.md)  | All four white corners in the D layer, oriented        |
| 3. [Middle edges](./03-middle-edges.md)    | Four middle-layer edges in their slots, oriented       |
| 4. [Yellow cross](./04-yellow-cross.md)    | Four U-edges' yellow stickers facing up                |
| 5. [Yellow corners](./05-yellow-corners.md)| All four U-corners' yellow stickers facing up          |
| 6. Last-layer corners (permute)           | Corners in their correct slots (orientation unchanged) |
| 7. [Last-layer edges (permute)](./06-permute-last-layer.md) | Edges in their correct slots — solved cube |

(Stages 6 and 7 share the same doc page, since the algorithms used
for both — T-perm and Y-perm — handle corners and edges together
in our beginner-method recipe.)

---

## 2. Why this order

Each stage is *constructive* — it adds correctly-placed pieces
without disturbing earlier stages. Specifically:

- Stages 1–2 build the D layer from below; the U layer is free
  scratch space throughout.
- Stage 3 fills the middle layer using only U-layer setup +
  algorithm + U-layer cleanup. Pieces dropped into the middle
  never come back up.
- Stages 4–7 work entirely within the U layer. The D and middle
  layers are preserved by every U-only algorithm. Sune, antisune,
  and the T/Y perms are constructed precisely to leave the
  bottom two layers alone.

A common beginner mistake (and a recurring agent failure mode —
see [../../ai/agent-playbook.md](../../ai/agent-playbook.md)) is to
run a U-layer algorithm to fix the U layer, then run a
"correction" that disturbs D. Trust the algorithms: if the
algorithm scrambles D, you're applying the wrong one — back up,
re-recognize, choose differently.

---

## 3. Orientation while solving

Convention used in every doc on this site: **white face on
bottom (D), green face in front (F)**, throughout all seven
stages. We do **not** flip the cube to put yellow on bottom for
the last layer — that would invert which face is "up" in our
algorithms.

Some online tutorials put white on top while solving the white
cross then flip; ours doesn't. Both are valid; ours has fewer
mental pivots.

---

## 4. Hill-climbing on progress_score

This project's runs expose a per-state `progress_score` —
roughly, the count of correctly-placed stickers normalized to
[0, 1]. Solvers (human and model) should treat each stage as a
local maximization problem:

```
After every algorithm:
  if progress_score increased:  proceed to the next piece
  if progress_score unchanged:  recheck recognition (you ran an identity)
  if progress_score decreased:  back out — the wrong algorithm fired
```

Single-turn moves rarely beat algorithm-applications for late
stages. If you find yourself trying single turns at stage 4+ and
seeing no gains, escalate to the algorithm bank — see
[../../ai/escalation.md](../../ai/escalation.md).

The full agent-side hill-climbing rules — including local-minimum
detection and the "compound algorithm" trigger — are in
[../../ai/progress-score.md](../../ai/progress-score.md).

---

## 5. What you need before starting

- Comfort with the move letters: [../notation.md](../notation.md).
- The mental model of pieces vs stickers:
  [../mental-model.md](../mental-model.md).
- The state format & coordinate map for talking about specific
  pieces: [../state-format.md](../state-format.md).

If any of those three feel shaky, read them first — every later
doc assumes them.

---

## 6. Total expected move count

A typical beginner-method solve:

| Stage              | ~moves | Cumulative |
|--------------------|--------|------------|
| White cross        | 6–8    | ≤8         |
| White corners      | 16–28  | ≤36        |
| Middle edges       | 16–32  | ≤68        |
| Yellow cross       | 6–7    | ≤75        |
| Yellow corners     | 7–14   | ≤89        |
| Permute last layer | 14–34  | ≤123       |

A perfectly-executed beginner solve runs ~50–80 quarter-turn
metric (QTM) moves on average. Not optimal — Kociemba averages
~22 — but with a 9-algorithm vocabulary instead of ~80.
