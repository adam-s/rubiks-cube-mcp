# Stage 5 — Yellow Corners (Orient)

Orient the four U-layer corners so their **yellow stickers all
face up**. After this stage, the entire U face is solid yellow.
Corners and edges may still be in the wrong slots — that's stage
6/7.

---

## 1. The goal

```
   U face viewed from above:

      D D D
      D D D
      D D D    (entirely yellow)
```

Sides may still show mismatched colors below the U layer.

---

## 2. Algorithms

```
sune:      R U R' U R U2 R'      (7 moves)
antisune:  R U2 R' U' R U' R'    (7 moves)
```

Both live in [../algorithms.md](../algorithms.md#4-sune-r-u-r-u-r-u2-r).
They orient three corners of the U layer simultaneously while
leaving D and the middle layer untouched.

---

## 3. Recognition: count the yellows on top

Look down at the U face. The **center** is always yellow (since
U is U). The 4 edges are all yellow on top (from stage 4). You
need to read the **four corners**: how many show yellow on
their U-sticker?

| Yellow corners up | Pattern name      | Algorithm      |
|--------------------|-------------------|----------------|
| 0                  | Cross-only / "all wrong" | Sune or antisune (any) |
| 1                  | Sune or antisune  | Position the lone yellow at UFL → sune; or at UBR → antisune |
| 2                  | Diagonal / Adjacent | Position carefully → sune  |
| 4                  | Solved            | Skip                |

(3 yellow-up is impossible due to parity.)

---

## 4. The four real cases

### Case A — Zero corners up

No yellow visible on top among the corners. Position the cube
in any orientation, run **sune**. After: one corner is now up
(case B) — re-recognize and continue.

### Case B — One corner up (the "fish" cases)

Exactly one yellow on top. Two sub-cases that look mirror-similar
but need different algorithms. The discriminator is **where the
correctly-oriented corner sits** when you've placed the cube in
canonical orientation:

- **Sune case.** Position the cube (rotate `y` / `y'` / `y2`) so
  the lone correctly-oriented corner sits at **UFL**. Run **sune**.
  After: the U face is fully yellow.

- **Antisune case.** Position the cube so the lone correctly-
  oriented corner sits at **UBR**. Run **antisune**. After: the
  U face is fully yellow.

(Verified mechanically: from a solved cube, `AntiSune(solved)`
leaves the lone U-correct corner at UFL — that's the state
sune solves. `Sune(solved)` leaves the lone U-correct corner at
UBR — the state antisune solves. So if you don't recognize CW
vs CCW intuitively, just locate the lone correct corner and
choose the algorithm by its position: UFL → sune, UBR →
antisune.)

### Case C — Two corners up

Two sub-sub-cases:

- **Diagonal pair correct** (UFL and UBR are up, or UFR and
  UBL): position so a yellow corner is at UBL; run sune. You
  drop into case B; re-recognize and apply.

- **Adjacent pair correct** (e.g., UFL and UFR are both up):
  position so the two correct corners are at the **back** of
  U; run sune. You drop into case B.

(Either way, two sune-class applications get you home from
case C.)

---

## 5. Don't stop after one sune unless it solved

The cube doesn't always solve in one sune. Casing matters:

```
   Case A → sune → ends in case B → sune → solved.   (2 applications)
   Case B → sune → solved.                          (1 application)
   Case C diagonal → sune → case B → sune → solved.  (2 applications)
   Case C adjacent → sune → case B → sune → solved.  (2 applications)
```

So you'll usually run sune twice across stage 5. That's fine.

---

## 6. Sune vs antisune choice

A simple rule: **default to sune**. It handles every case
adequately. Antisune is only strictly needed when you want to
solve case B in one shot via the CCW recognition.

If you don't recognize CW vs CCW reliably, just run sune from
case B with the lone-correct-corner at UFL — if the cube isn't
solved after that, you had antisune-recognition; rotate the
cube so the (still-) lone-correct-corner sits at UBR and run
antisune. (Two sunes back-to-back also work, since sune × 2
= antisune-from-a-different-rotation in the right setup.)

---

## 7. Common failure modes

1. **Wrong anchor placement.** Sune from case B with the
   lone-correct corner anywhere other than **UFL** leaves you
   in a different case rather than solved. Antisune anchor is
   **UBR**. Always confirm the anchor before firing.

2. **Counting U center as a corner.** The center is always
   yellow; only count the four U-layer corner cubicles.

3. **Confusing sune with the F-conjugate cross algorithm
   (`F R U R' U' F'`).** They look superficially similar.
   `F R U R' U' F'` is for stage 4 (edges); sune is for
   stage 5 (corners). Different shapes; different effects.

4. **Sune applied to a fully-oriented U face.** This *un-orients*
   it. If `progress_score` decreases right after a sune, you
   were already at case D — back out (run antisune if you can,
   or run sune 5 more times to make a full cycle of 6).

---

## 8. Success check

The U face is solid yellow:

```
   D D D
   D D D
   D D D
```

All other layers may still have permutation errors. The U-layer
side stickers (top row of F/R/L/B) may not match their centers
yet — that's stage 6/7.

`progress_score` after stage 5: ~0.85.

---

## 9. Next: permute the last layer

Slot the four U-layer corners and edges into their correct
positions. See
[06-permute-last-layer.md](./06-permute-last-layer.md).
