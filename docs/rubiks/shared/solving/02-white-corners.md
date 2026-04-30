# Stage 2 — White Corners

Insert the four white corners into the D layer, one at a time,
without disturbing the white cross. After this stage the entire
**D layer** (and the bottom row of every side face) is solved.

---

## 1. The goal

The cube viewed from below looks like a solid white face:

```
     [U][U][U]
     [U][U][U]
     [U][U][U]
```

…and the bottom row of each side face matches that face's center
color end-to-end (not just the middle, as in stage 1):

```
F-bottom row:   F F F
R-bottom row:   R R R
L-bottom row:   L L L
B-bottom row:   B B B
```

---

## 2. Algorithm: sexy move (and its mirror)

Both algorithms live in
[../algorithms.md](../algorithms.md#1-sexy-move-r-u-r-u). Recap:

```
sexy:        R U R' U'
mirror sexy: L' U' L U
```

The trick: every white corner has a "home slot" in the D layer
(one of UFR↔DFR, UFL↔DFL, UBR↔DBR, UBL↔DBL — all flipped down).
Sexy lifts the UFR-cubicle's contents down into the D layer and
back up, rotating it 120° in the process. Six applications =
identity. **One** application takes a corner sitting *above*
its slot in a specific orientation and drops it home, oriented.

---

## 3. The recipe

Per corner, four steps:

### 3a. Find the corner

Either it's already in the D layer (in some slot, oriented some
way) or it's in the U layer.

### 3b. If it's in D but not solved

It might be in the wrong D slot, or the right slot but
mis-oriented. **Either way, lift it out into U first.** Run a
single sexy from any orientation that brings it up: e.g., if the
corner is at DFR, run one `R U R' U'` — you don't even need to
think about the destination yet. After this, the corner is in
the U layer; treat it as the "in U" case.

Common mistake: trying to "fix" an in-place misoriented corner
with a single half-turn. Don't — the corner can't reorient
without leaving the slot. Lift, then place.

### 3c. Set up: bring the corner above its home slot

In the U layer, rotate `U` / `U'` / `U2` until the white corner
is sitting **above its destination slot** (the U-layer cubicle
directly above where it belongs). E.g., the white-green-red
corner belongs at DFR, so set it up at UFR.

### 3d. Recognize orientation, then insert

Look at where the **white sticker** of the now-positioned UFR
corner is facing. Three cases:

| White sticker faces | Algorithm                                  | Move count |
|----------------------|--------------------------------------------|------------|
| **Right** (toward R) | `R U R' U'` (sexy, once)                   | 4          |
| **Front** (toward F) | `F' U' F U` (mirror sexy on F)             | 4          |
| **Up** (on U face)   | `R U R' U' R U R' U' R U R' U'` (sexy ×3)  | 12         |

The last case is the worst. Three sexies twist the corner by
+120°×3 = 360° (back to the original orientation, but moved
through three different positions). Working as designed.

There's a shortcut for the white-up case: do one sexy, *then* a
U' to reposition (since the corner is now at UFL after one
sexy), then continue. Many beginners just memorize "sexy ×3 if
white is up." Cheap memory, slightly more moves.

---

## 4. Going in order

Build the four corners in any order — each one is independent
because sexy preserves the cross. Pick the order that minimizes
setup turns: if a corner is already nearly in place, do that one
first.

The order affects only ergonomics, not correctness.

---

## 5. Success check

After all four:

```
ascii layout, viewing the cube normally:

         (top — U layer, scrambled)
         ? ? ?
         ? ? ?
         ? ? ?

L L L    F F F    R R R    B B B    ← all four bottom rows correct
? ? ?    ? ? ?    ? ? ?    ? ? ?
? ? ?    ? ? ?    ? ? ?    ? ? ?

         (D — entirely white)
         U U U
         U U U
         U U U
```

`progress_score` after stage 2: ~0.50 (D layer + bottom side
rows = ~27 of 54).

---

## 6. Common failure modes

Three recurring mistakes (agent and human):

1. **Setup-then-no-undo.** You rotate U to set up, run the
   algorithm, then forget the algorithm itself moved U pieces.
   **The U-layer state after a sexy is not the same as before.**
   Re-look at U before queuing the next corner; don't carry old
   U-positions in your head.

2. **Forgetting the white-up case takes 12 moves.** If you
   recognize "white up" and queue a 4-move algorithm, the corner
   ends up rotated wrong. Either run the 12-move sequence or
   first lift to white-out via one sexy, then proceed.

3. **Inserting from the wrong slot.** Sexy works on the **UFR**
   cubicle, not any other. If the corner is above UFL with
   white facing R, you can't sexy that — either rotate the cube
   `y'` (changing your "front" reference), or use the **mirror
   sexy** `L' U' L U` from the UFL slot.

The agent-side version of these warnings — including the sexy
pre-setup trap — lives in
[../../ai/agent-playbook.md](../../ai/agent-playbook.md).

---

## 7. Next: middle edges

D layer is locked. Now we lift four edges from U into the
middle layer, completing the bottom two layers (F2L). See
[03-middle-edges.md](./03-middle-edges.md).
