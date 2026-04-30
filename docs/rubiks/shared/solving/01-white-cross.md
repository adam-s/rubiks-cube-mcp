# Stage 1 — White Cross

Four white edges placed on the D face, each with its **second
color matching the side-center** it touches. This is the only
stage with no required algorithms — it's pure
turn-by-turn intuition over a small search space (12 edges, 4
slots).

---

## 1. The goal

The cube viewed from below at the end of this stage:

```
            (D face, viewed from above through the cube)

                   B
                 ┌───┐
                 │ U │            ← white-blue edge (UB pair),
                 │   │              white facing D, blue facing B
              ┌──┴───┴──┐
            L │U  W  U  │ R       ← W = white center
              │         │
              │  W W W  │
              │         │
              │U  W  U  │
              └──┬───┬──┘
                 │ U │            ← white-green edge (UF pair)
                 └───┘
                   F

   Each [U] tile here is the *D-face sticker* of a white edge —
   it's white. The corresponding side-faces show their own colors,
   matching their centers.
```

If you bring the cube up to look at it normally (white on D,
green on F), the **bottom row of every side face shows that
face's center color in its middle position**, and the four white
edges are tucked under D.

---

## 2. Strategy: don't memorize, deduce

Cross-building is one edge at a time. For each white edge:

1. **Find it.** It's somewhere among the 12 edge cubicles.
2. **Bring it to the U layer** with white facing **down or out**
   (not stuck on the side touching another U-edge — see step 4).
3. **Position it above its target slot** with one or two `U` /
   `U'` / `U2` turns.
4. **Drop it in** with the right side-face turn.

The descent move depends on the edge's orientation:

| Where the white sticker is | Move |
|----------------------------|------|
| White facing **down** (already on D, but in wrong slot) | Two-step: turn the side-face 180° to lift, reposition U, then drop. See §3. |
| White facing **outward** (on side-face, top row) | Half-turn the side-face: `F2`, `R2`, `L2`, or `B2` |
| White facing **up** (on U face) | One pre-orient turn then a side-face quarter turn |

### 2a. The simplest case (white facing out, top row)

Edge at UF, white on the F-side (so the F-face top-middle is
white), other color faces U:

```
       ┌─ U ─┐
       │? * ?│
       │* U *│
       │? F ?│   ← F-face's top sticker shows F (matching), but
       │     │     wait — we said white was on F-side, so:
       │? * ?│
       │? F ?│   ← top-middle of F is white (i.e. shows U)
       │     │
       └─ — ─┘
```

Run `F2`: the white edge swings from the top of F to the bottom
of F, into the cross slot. Done.

Same shape applies on R (`R2`), L (`L2`), B (`B2`). This is the
**edge-drop family** — see
[../algorithms.md](../algorithms.md#3-edge-drop-family-f2--r2--l2--b2).

### 2b. White facing up (on U face)

Edge at UF, white facing **up** (so the U-face shows white at
position 7, and the F-face top sticker shows the side-color):

```
       ┌─ U ─┐
       │? * ?│
       │* U U│   ← U(7) is white, but it's already U-color so
       │? F ?│     this row is "?* U *" — pretend U(7) is W
       └─ — ─┘
```

Two equivalent recipes:

- **Cycle through the side**: `F' R F` if the side-color on the
  F-face top is red (going to UR slot), or analogous setups —
  but these add moves.
- **Lift & drop**: `F U' R U` style — better to *not* memorize.
  Instead: just rotate U so the edge sits above a side it can
  belong to, then turn the side face once to put white *out*,
  then half-turn to drop. Three moves.

### 2c. White on the side, oriented toward U (the bad case)

Edge at FR, white facing **U** (top-row sticker of F or R is
white). One side-face quarter turn brings it to U layer with
white facing the wrong way; another quarter turn puts white
outward; then proceed as 2a.

For example: white-green edge at FR, green facing F, white
facing U. Run `F'` to put white on the F top-middle (white
facing out, top row), then `F2` to drop. Two-move recipe:
`F' F2 = F` — wait, that simplifies to `F`. So `F` rotates
the white edge into the F-bottom-middle slot directly. Always
simplify your sequence; if a two-move plan reduces to one, take
the one.

---

## 3. The "white edge already in D, wrong slot" case

White edge sits in the D layer with white correctly facing down,
but in the wrong slot (its side-color doesn't match the side
center it touches).

Standard fix: lift it out, set it up, drop it back.

```
e.g. white-red edge at the DF slot (white on D, red on F).
We want it at DR (white on D, red on R).

  R'      ← lift it out of D into the F-R-U region (now at FR)
  U       ← move it on the U layer to above its target slot
  R       ← drop it back in
```

(`R' U R` for this specific case — three moves. Mirror sides
analogously.)

---

## 4. Plan the order, not the moves

Once an edge is in the cross, leaving it there during subsequent
edge-placement is the constraint. Two heuristics:

- **Place opposite edges first.** UF and UB before LF and RF —
  fewer overlaps.
- **Approach from the opposite side.** If you're inserting via
  `F2`, you're disturbing the D-layer F-slot edge already in
  place — only do it when that slot is empty.

Worst-case for a beginner: 8 moves for the cross. With practice
4–6.

---

## 5. Success check

```
get_state(representation="ascii")
```

Expect: bottom row of F shows F-center color in the middle,
ditto for R/L/B. Five stickers on D matching D-color (the
center + four edges). Corners can be anywhere.

`progress_score` after the cross: ~0.30 (the cross + the centers
account for ~16 of the ~54 sticker-positions).

---

## 6. Next: white corners

With the cross in place, all setup for corner insertion has a
fixed reference: the two side-stickers of every cross edge tell
you where each corner *belongs*. See
[02-white-corners.md](./02-white-corners.md).
