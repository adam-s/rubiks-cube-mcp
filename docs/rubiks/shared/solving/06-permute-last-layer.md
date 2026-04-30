# Stages 6 & 7 — Permute the Last Layer

Move the U-layer corners and edges into their correct slots.
After this stage the cube is **solved**.

This combines two beginner-method stages into one page because
our algorithm bank (T-perm and Y-perm) handles corners + edges
together.

---

## 1. The goal

Solved cube. Every face shows nine of its center color.
`progress_score == 1.0`.

---

## 2. Algorithms

Two:

```
T-perm:  R U R' U' R' F R2 U' R' U' R U R' F'
Y-perm:  F R U' R' U' R U R' F' R U R' U' R' F R F'
```

Both live in
[../algorithms.md](../algorithms.md#8-t-perm-r-u-r-u-r-f-r2-u-r-u-r-u-r-f) and
[../algorithms.md](../algorithms.md#9-y-perm-f-r-u-r-u-r-u-r-f-r-u-r-u-r-f-r-f).

**T-perm** cycles `(UFR UBR)(UR UL)` — adjacent corner swap on the
right side + opposite-edge swap (UR ↔ UL).
**Y-perm** cycles `(UFR UBL)(UL UB)` — diagonal corner swap +
adjacent-edge swap (UL ↔ UB).

(Both verified mechanically against the project's `apply_moves`.)

This is a minimal 2-algorithm vocabulary for stages 6/7. Most PLL
cases resolve in one application; some require two (e.g., a pure
edge 3-cycle takes one perm to break into a 2-cycle, then another
to finish).

---

## 3. Recognition

After stage 5, the U face is solid yellow. Look at the
**top-row** stickers of F, R, B, L (the last unsolved row of
each side face). You need to know:

- Which **corners** are home? (A corner is home iff its three
  side-stickers all match the centers it touches.)
- Which **edges** are home? (An edge is home iff both its
  side-stickers match.)

Solved corners can be in the right slot but not yet noticeable
in the top row — but with corners *oriented* (stage 5), correct
position implies all three side-stickers match. Same for edges.

### 3a. Corners first

Find a side face where **the entire top row is the same color**
— that face's color matches its center, meaning **both U-layer
corners on that face are home**. There's one of three cases:

| Solved corners | Pattern | Algorithm path                       |
|----------------|---------|--------------------------------------|
| 4              | Solved corners; only edges may need work | skip to §3b  |
| 2 adjacent     | One side has a matching top row     | T-perm or Y-perm sets the rest |
| 0 or non-adjacent | Two diagonal corners need swap   | Y-perm                       |

Position the cube so:

- **Adjacent-pair-solved**: rotate the cube (`y` / `y'` / `y2`) so
  the matching corner pair (the "headlights") is on the **left
  face**. UFL and UBL must show the same L-face color. The
  swapped pair sits at UFR ↔ UBR. Apply **T-perm** to swap them.
  (T-perm also swaps the UR ↔ UL edges in the same pass; if those
  needed to swap anyway, you finish in one alg.)

- **No solved pair / diagonal swap**: position so the home
  diagonal is **UFL & UBR** — those two corners must already
  show their correct colors on the L+F and R+B faces respectively.
  The swapped pair is then UFR ↔ UBL. Apply **Y-perm**. (Y-perm
  also swaps UL ↔ UB edges; this combined cycle is exactly what
  fits the diagonal-swap case.)

### 3b. Edges

After corners are home, look at the four U-layer edges. One of
three cases:

| Edges home | Pattern        | Algorithm |
|------------|----------------|-----------|
| 4          | Solved cube    | done      |
| 1          | One edge home; others 3-cycle | One T-perm or Y-perm with the home edge at U-back |
| 0          | All edges off  | Apply T-perm once first to break it into "1 home"; then re-recognize. |

(2 home is impossible — edge parity prevents it. If you think
you see "exactly 2 home," look again; either 1 or 3 are
actually home.)

For the 1-home case (corners are already home): a pure 3-edge
cycle is **not** directly solvable in one application of T-perm
or Y-perm — both algorithms also swap two corners, which would
un-home the corners you already solved.

Recipe with the 2-algorithm vocabulary:

1. Apply **T-perm** anyway. Corners get swapped, and the edge
   3-cycle becomes a different state.
2. Re-recognize the new corner state. It's now an
   adjacent-corner-swap (because T-perm un-solves a 2-corner pair).
3. Apply the appropriate perm again to fix corners; the edges
   often resolve simultaneously.

Worst case: 2 algorithm applications for a stuck 3-cycle.

If you find yourself frequently in pure-3-edge-cycle territory,
add a third algorithm to your vocabulary — the **Ua-perm**
(`R U' R U R U R U' R' U' R2`) is a clean 3-edge-cycle that
preserves all corners and is widely taught for this case. It's
not in this project's default bank because the user accepted the
"two algorithms cover most cases, accept the cost" tradeoff.

---

## 4. T-perm side effect on edges

T-perm isn't a corner-only swap — it also swaps **UR ↔ UL** in
the same pass. The combined cycle (UFR UBR)(UR UL) is what
makes T-perm useful for the case "adjacent corner swap with
opposite edges also swapped." If you only need the corner swap
and your edges were already home, T-perm un-homes the edges.

Same caveat for Y-perm: it's (UFR UBL)(UL UB) — the corner swap
*and* the adjacent edge swap fire together.

Bottom line: only run T-perm or Y-perm when **both** the corner
condition and the edge condition match. Otherwise use a setup
or accept multiple applications.

---

## 5. The recipe

1. **Recognize corners.** Find one matching top row, or
   recognize a diagonal swap.
2. **Position the cube.** Match the algorithm's expected setup
   (matching pair at back / diagonal along front-back).
3. **Run T-perm or Y-perm.** Once.
4. **Re-recognize.** Either solved, or one stage closer.
5. **Recognize edges if needed.** Find the home edge, position
   it at UB, recognize cycle direction.
6. **Run T-perm or Y-perm.** Once. Solved.

A typical solve: 0–2 corner-perms + 0–1 edge-perms = 0–3 final
algorithms. Worst-case ~50 moves total in this stage.

---

## 6. Common failure modes

1. **Skipping the position step.** Both algorithms have
   strict setup expectations. Running T-perm with the matching
   pair at *front* breaks the cube further.

2. **Using T-perm when corners are already home.** It will
   un-home them. Always check corners before running corner
   algorithms.

3. **Misreading edge cycle direction.** If a Y-perm leaves
   the cube worse, you had a CW cycle (T-perm territory).
   Two T-perms also resolve a CCW cycle (just slower).

4. **Looking at the wrong sticker for "home edge."** A U-edge
   is *home* when both its side stickers match — not just the
   one facing you.

---

## 7. Success check

```
get_state() == solved_facelet()
progress_score == 1.0
```

All six faces solid. Cube is solved.

---

## 8. After the solve

If a coach is reviewing the solve, the standard scoring metrics
are:

- **Solved (bool)** — was the final state the solved facelet?
- **Move count** — quarter-turn metric (QTM): each `'` or
  bare-letter is 1, each `2` is 2.
- **Turns** — calls to `apply_moves` (lower = fewer
  algorithm-applications).
- **Wall-clock and cost** — see [../../ai/progress-score.md](../../ai/progress-score.md).

For agent-side metrics and what "good enough" looks like, see
[../../ai/agent-playbook.md](../../ai/agent-playbook.md).
