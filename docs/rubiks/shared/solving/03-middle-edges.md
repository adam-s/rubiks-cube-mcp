# Stage 3 — Middle Edges

Place the four middle-layer edges (`FR`, `FL`, `BR`, `BL`) into
their slots, oriented. After this stage the bottom two layers
are solved (F2L complete) and only the U layer is scrambled.

---

## 1. The goal

The bottom two layers form a complete prism: D layer fully
solved (from stage 2), middle row of each side face also solved.

```
F-face:                       R-face:
   ? ? ?     (U row)             ? ? ?
   F F F     (middle)            R R R
   F F F     (D row, locked)     R R R

L-face:                       B-face:
   ? ? ?                         ? ? ?
   L L L                         B B B
   L L L                         B B B

D-face: U U U / U U U / U U U   (locked from stage 2)
```

The U layer remains arbitrary — that's the next four stages'
problem.

---

## 2. Algorithms

Two mirror algorithms, both in
[../algorithms.md](../algorithms.md#6-middle-layer-edge-insert--right-u-r-u-r-u-f-u-f).

```
right insert:  U R U' R' U' F' U F      (target slot: FR)
left insert:   U' L' U L U F U' F'      (target slot: FL)
```

These take an edge in the **U layer** and lower it into a
**middle-layer slot adjacent to F**. To target FR or FL you
work directly. To target BR or BL, first rotate the cube
(`y` or `y2`) so the back becomes front, then run the same
algorithm.

---

## 3. The recipe

Per edge:

### 3a. Find a U-layer edge that doesn't belong in U

Look at the four U-layer edges. A U-layer edge "belongs in U"
iff one of its two stickers is U-color (yellow). If neither is
U-color, it's a middle-layer edge that needs lifting down.

If all four U-edges are U-color edges, **no middle edge is in
U** — see §4 (a middle-layer edge is stuck in a middle slot,
wrong orientation or wrong place).

### 3b. Set up the U-layer edge

Rotate `U` / `U'` / `U2` so the target edge sits at UF with the
**F-color sticker (the sticker matching the F-center) facing
F**, not U. The other sticker (which will end up on R or L)
faces U.

Example: green-red edge (belongs at FR slot). Set up so it sits
at UF with green facing F and red facing U.

### 3c. Insert

Look at where the **non-F-color sticker** of that edge is
pointing.

| Non-F sticker matches | Algorithm           | Inserts to |
|-----------------------|---------------------|------------|
| R-color (on top)      | right insert        | FR         |
| L-color (on top)      | left insert         | FL         |

The algorithm fires and the edge ends up where it should.

### 3d. Repeat for the next missing edge

If the next target is BR or BL: do `y` (rotate the whole cube
so what was R is now F, or what was B is now F) and treat the
new front as front. After all four placed, undo any cube
rotations to return to canonical orientation.

---

## 4. The "edge stuck in a middle slot" case

If you can't find a middle edge in U, one is occupying its slot
(or the wrong slot) but oriented wrong, or oriented right but in
the wrong slot.

The fix: **run either insert algorithm with garbage in U** to
*evict* the bad edge into U. Then proceed normally.

E.g., wrong edge sits at FR. Run `U R U' R' U' F' U F` (treating
whatever's at UF as the target). The bad edge gets ejected to U
and a U-edge takes its place — likely also wrong, but now you
can recognize and re-set up properly.

This is the right move even though it temporarily decreases
`progress_score` — local minima are real. See
[../../ai/escalation.md](../../ai/escalation.md).

---

## 5. Common failure modes

1. **Misreading orientation.** "F-color matches F-center" is
   easy to confuse when the U-layer rotates. After every
   `U` / `U'`, re-read the U-layer rather than carrying state.

2. **Skipping the setup turn.** The algorithms assume the
   target edge is at UF. If you run them with the target at
   UR, you'll insert an edge — just the wrong one.

3. **Forgetting to mirror for BR/BL.** Without a `y` rotation,
   right-insert on the back slot inserts something else and
   leaves the cube worse than before.

4. **Running both algorithms in sequence "to be safe."**
   Running right then left does **not** insert two edges; it
   shuffles the U layer in a way that may even un-place the
   first edge. Use one alg per edge.

---

## 6. Success check

```
get_state(representation="ascii")
```

Expect the bottom two rows of every side face to match that
face's center color, and the entire D face white. Only the U
face and the U-layer edge/corner stickers should still be
mixed.

`progress_score` after stage 3: ~0.65–0.70. The remaining four
stages turn the last layer.

---

## 7. Next: yellow cross

Last-layer orientation begins. We orient the four U-edges so
yellow faces up — see [04-yellow-cross.md](./04-yellow-cross.md).
