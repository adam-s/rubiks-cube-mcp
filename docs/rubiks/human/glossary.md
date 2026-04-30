# Glossary

Plain-English terms in the order you're likely to hit them.
Cross-linked back to the technical pages where each is used
formally.

---

**Algorithm.** A short, named, memorized sequence of moves
that produces a specific transformation. Examples: sexy
(`R U R' U'`), sune (`R U R' U R U2 R'`). Distinct from
"a sequence" (any moves) — algorithms have names because
solvers reach for them by name. List of every algorithm we
use: [../shared/algorithms.md](../shared/algorithms.md).

**Center.** A single sticker glued to a piece that doesn't
move during face turns; it can only spin in place. Each face
has one center, and the center's color defines the face. See
[../shared/mental-model.md §4](../shared/mental-model.md#4-centers-anchor-the-world).

**Conjugate.** A sequence of the form "setup, alg, setup-undone"
— written `[X : alg]`. Lets a one-slot algorithm act on any
slot by temporarily moving the target into the alg's home
position. See [../shared/mental-model.md §6](../shared/mental-model.md#6-setup-moves-and-conjugates).

**Corner.** A piece with three stickers, sitting at a corner
of the cube where three faces meet. Eight per cube. See
[../shared/state-format.md §4](../shared/state-format.md#4-edge--corner-coordinates)
for naming conventions.

**Cross.** The first stage of beginner-method solving — four
edges of one color (white, in our convention) placed on one
face with side-colors matching their centers. See
[../shared/solving/01-white-cross.md](../shared/solving/01-white-cross.md).

**Cubicle (or "slot").** A *position* on the cube, as opposed
to a *piece*. The "UFR cubicle" is always the upper-front-right
corner location; the *piece* sitting there changes as you turn
the cube. Distinguishing the two is necessary to talk about
solving (you're trying to get the right *piece* into each
*cubicle*).

**D / Down.** The bottom face. In our orientation, white.

**Edge.** A piece with two stickers, sitting between two
faces. Twelve per cube.

**F / Front.** The front face. In our orientation, green.

**F2L (First Two Layers).** The state after solving stages 1,
2, and 3 — the bottom two layers complete, only the U layer
to go.

**Face.** One of the six 3×3 faces of the cube (U, R, F, D,
L, B). Also a verb: a sticker "faces" a direction
(e.g., "the white sticker faces up").

**Facelet string.** The 54-character text encoding of a cube
state used by Kociemba's solver and by our `apply_moves` tool.
Format: 9 stickers per face, face order URFDLB. See
[../shared/state-format.md §1](../shared/state-format.md#1-the-canonical-string).

**Inverse / prime.** A move's inverse undoes it. Written with
an apostrophe: `R'` is the inverse of `R`. In speech: "R-prime"
or "R-inverse." Half turns are their own inverse: `R2 == R2'`.

**Layer.** A horizontal slice of three rows of stickers — the
U layer, the middle (E) layer, the D layer. Solving order:
D first (cross + corners), then middle (edges), then U
(orient + permute).

**LBL (Layer-By-Layer).** The beginner method this project
uses. Slowest of the practical methods, but smallest algorithm
vocabulary.

**L / Left.** The left face. In our orientation, orange.

**Move.** One face turn: `R`, `U2`, `F'`, etc. Distinct from
*algorithm* (a sequence of moves).

**Orientation.** Which way a piece is rotated within its
cubicle. A corner has 3 orientations; an edge has 2. Every
piece can be in the right *slot* but the wrong *orientation*.

**Permutation.** Which cubicle a piece is in. Stages 6 and 7
are pure-permutation stages: orientation is already done; we're
only moving pieces between slots.

**Piece (or "cubie").** One of the 26 physical units of the
cube — 6 centers, 12 edges, 8 corners. Each piece's stickers
travel together; you can't move stickers between pieces.

**Progress score.** A heuristic our harness computes: fraction
of stickers that match their face center. Range [0, 1]; solved
= 1.0. Used by agents to hill-climb. Detailed semantics at
[../ai/progress-score.md](../ai/progress-score.md).

**R / Right.** The right face. In our orientation, red.

**Setup move.** A move applied before an algorithm to put the
target piece in the alg's home slot. Must be undone after the
alg by applying its inverse — see *conjugate*.

**Sexy move.** The 4-move sequence `R U R' U'`. Universal
building block for white-corner insertion and many last-layer
algorithms.

**Singmaster notation.** The standard cube-move notation:
single-letter face names (U/D/F/B/L/R), apostrophe for
inverse, `2` for half-turn. Named after David Singmaster. Our
project uses this throughout.

**Solver.** A program that takes a cube state and returns a
solving sequence. We use Kociemba's two-phase algorithm via
the `kociemba` Python package, exposed as `solve_hint()` on
the MCP server.

**Sticker.** One of the 54 colored squares on the cube's
surface (excluding the 6 internal stickers nobody sees).
Stickers move only as part of pieces.

**Sune.** The 7-move algorithm `R U R' U R U2 R'`. Orients
three corners of the U layer simultaneously.

**T-perm / Y-perm.** Last-layer algorithms that permute pairs
of corners and edges. T-perm: adjacent swap. Y-perm: diagonal
swap. See [../shared/algorithms.md §8-9](../shared/algorithms.md#8-t-perm-r-u-r-u-r-f-r2-u-r-u-r-u-r-f).

**U / Up.** The top face. In our orientation, white when
solving the cross/corners; yellow once we get to the
last-layer stages. (We don't flip the cube — yellow shows up
on top because the cube's natural orientation has white on
bottom *before* solving begins; the bottom face is white once
solved.)

**WCA.** World Cube Association — governing body for
speedcubing competitions. Our scrambles and color scheme follow
WCA standards.

**Wide move.** A move that turns *two* layers (e.g., `Rw` or
`r` = right face + middle slice). Used in some advanced
algorithms; rare in the beginner method.
