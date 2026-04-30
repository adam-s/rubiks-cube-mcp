# Mental Model

What a face turn actually does to the cube — at the level a solver
needs, no more. Read this once before every other doc on this
project's solving methods. Without it, the algorithms read as
incantations.

---

## 1. Pieces, not stickers

A cube has 26 visible **pieces**:

- **6 centers** — one sticker, fixed relative to each other.
- **12 edges** — two stickers, one piece per pair of adjacent faces.
- **8 corners** — three stickers, one piece per intersection of three
  faces.

Stickers belonging to the same piece **travel together forever**.
You can't put a corner's three colors onto three different pieces.
Every algorithm preserves piece identity; it only relocates and
reorients pieces.

The most common reasoning error from a beginner (human or model) is
treating the 54 stickers as 54 independent things. They are 6 + 12×2 +
8×3 = 50 stickers (the 6 hidden internal "stickers" don't exist), and
they live in 26 piece-bundles. Plan in pieces; verify in stickers.

---

## 2. What a face move does

`R` (a 90° CW turn of the right face viewed from the right) does
**two things at once**:

1. **Rotates the 9 stickers of the R face** as a block — a quarter
   turn about the R-face center. The center stays put; the 8 stickers
   around it cycle: corners cycle through corners, edges through
   edges.
2. **Cycles a 12-sticker belt** around the four faces adjacent to R
   (in `R`'s case: U, F, D, B). Each turn shifts the belt by one
   step. A 90° face turn = a 4-cycle on three rings of 4 stickers.

That's it. No piece travels alone; rings move atomically.

---

## 3. Cube rotations are not moves

`x`, `y`, `z` rotate the **whole cube**. They change which face is
"in front of you" without changing any piece's relationship to any
other piece. After `y`, the cube is *physically identical*; only the
reader's frame moved.

This matters because algorithms are written from a specific frame
(usually U-on-top, F-in-front). To apply a sexy move
([R U R' U'](./solving/02-white-corners.md)) to a corner that's
currently above the L face, rotate `y'` first to put that corner
above F, do the sexy, then `y` to restore — or rewrite the sexy as
`F U F' U'`. Both work; pick what's clearer.

---

## 4. Centers anchor the world

Centers are the only pieces that don't move during face turns
(they only spin in place). Because they're fixed, the **center
defines the face's color**. You don't have a choice about where
white goes: white belongs on U because the U center is white.

A consequence: when starting a solve, you don't pick "where to put
white" — you find white and orient so the white center is up. From
then on, every white sticker is migrating toward U.

---

## 5. The "wedge" abstraction

When solving by layers, you'll often think of the cube as three
horizontal slabs:

- **U layer** — the top 9 stickers of U + the top row of F, R, B, L.
- **E layer (middle)** — the middle row of F, R, B, L.
- **D layer** — analogous, bottom.

Layer-by-layer solving (see [solving/00-overview.md](./solving/00-overview.md))
fills these in order: D layer first (cross + corners), then E layer
(middle edges), then U layer (orient and permute the last layer).
The convention in this project is **white-on-bottom while solving
the first layer**, then we keep that orientation. Some references
say "white cross on top" — same algorithms, mirrored worldview.

---

## 6. Setup moves and conjugates

Many algorithms only solve a piece in a *specific* position. To use
them on a piece elsewhere, you do **setup moves** first — temporary
turns that move the target piece into the alg's home slot — apply
the algorithm, then **undo the setup** in reverse order.

```
[setup : alg] = setup, alg, setup'   (then setup undoes)
```

The setup is reversible by definition because every face turn has an
inverse. This is why algorithms are written for one slot only: with
setups, that one alg covers every symmetric case.

---

## 7. Hill-climbing on partial solves

Most beginner methods aren't optimal. They trade move count for a
small fixed vocabulary of algorithms. After each algorithm, the
cube should be **demonstrably more solved**: more pieces in their
home positions, more stickers matching their centers. If your
sequence ends with the cube in roughly the same shape as it started,
you ran an identity sequence — back up and pick a different setup.

The agent variant of this rule, including the `progress_score`
heuristic and what to do when single turns stall, lives in
[../ai/progress-score.md](../ai/progress-score.md).
