# Cube Representations

A catalog of symbolic representations for a standard 3×3 Rubik's cube, with
guidance for agents using our MCP server to choose the one that best fits
their reasoning style. Descriptive (what formats exist) *and* prescriptive
(what we pick as canonical, what the API surface looks like).

---

## 1. Why Multiple Representations

A cube has one physical state space; the *symbolic* formats we render it in
are not fungible for an LLM. Empirically, accuracy on identical tasks shifts
by double-digit points depending on representation.

- **Facelet strings** — compact, unambiguous, but illegible without the index diagram.
- **Unfolded ASCII nets** — readable, spatial, but three of six face-adjacencies are visually broken.
- **Cubie-centric JSON** — makes the "stickers on a piece travel together" invariant explicit.
- **Coordinate / permutation tuples** — solver-shaped, not LLM-shaped.

The bet: let the caller pick. Internally we store one canonical form and
convert on the way out.

---

## 2. Standard Conventions (Authoritative)

These are the conventions we conform to. Deviations are bugs.

### 2.1 Face naming — Singmaster

Six faces: **U** (Up), **D** (Down), **F** (Front), **B** (Back), **L**
(Left), **R** (Right). Centers never move relative to each other; a face is
"solved" when its nine stickers match the center color.

### 2.2 Canonical orientation & color scheme

WCA scrambling orientation: **white on top (U), green in front (F)**.

| Face | Color  | Hex       |
|------|--------|-----------|
| U    | White  | `#FFFFFF` |
| D    | Yellow | `#FFED00` |
| F    | Green  | `#009E60` |
| B    | Blue   | `#0051BA` |
| L    | Orange | `#FF5800` |
| R    | Red    | `#C41E3A` |

Opposite pairs: U/D, F/B, L/R.

### 2.3 Kociemba facelet string (the interop standard)

Defined at kociemba.org/cube.htm; consumed by every standard solver.

- **Face order: U R F D L B.** Exact, not pronounceable.
- **54 characters**, 9 per face, row-major within each face viewed in canonical orientation.
- Each char is the **face letter of the center matching the sticker's color**.

Solved string: `UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB`

Face-index diagram:

```
             |  0  1  2 |
             |  3  4  5 |   ← U
             |  6  7  8 |

 36 37 38   18 19 20    9 10 11   45 46 47
 39 40 41   21 22 23   12 13 14   48 49 50     ← L  F  R  B
 42 43 44   24 25 26   15 16 17   51 52 53

             | 27 28 29 |
             | 30 31 32 |   ← D
             | 33 34 35 |
```

Centers at indices 4, 13, 22, 31, 40, 49. Reachability adds: each letter
appears 9 times, corner/edge permutation parities match, corner-orientation
sum ≡ 0 mod 3, edge-orientation sum ≡ 0 mod 2.

### 2.4 Singmaster move notation

Base set (18 face turns): `U U' U2  D D' D2  F F' F2  B B' B2  L L' L2  R R' R2`.
Bare letter = 90° CW viewed from outside that face. `'` = CCW. `2` = 180°.
WCA scrambles use only this set.

---

## 3. Representation Catalog

All examples represent the same two states: **solved**, and **S1** = `R U R' U'` applied to solved.

### 3.1 Facelet string (Kociemba)

54-char string, face order URFDLB, row-major within each face.

- **Solved:** `UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB`
- **S1:** `UULUUFUUFRRUBRRURRFFDFFUFFFDDRDDDDDDBLLLLLLLLBRRBBBBBB`
- **Strengths.** Compact, interop-standard, byte-comparable.
- **Weaknesses.** Illegible without the index diagram; no spatial cue.
- **Used by.** `kociemba`, `cubejs`, `min2phase`, WCA scramble tooling.

### 3.2 Cubie model (piece-permutation + orientation)

Four arrays: `cp[8]`, `co[8]`, `ep[12]`, `eo[12]`. `cp[i]` = which corner
piece sits at position `i`; `co[i]` = its twist (mod 3). Edges analogous,
flip mod 2.

- **Strengths.** Move = one permutation + one mod-3/mod-2 update (cheap, structural). Ideal for piece-addressed reasoning.
- **Weaknesses.** Two moduli, easy to misread; orientation encoding is reference-frame-dependent.
- **Used by.** Kociemba two-phase solver, group-theory treatments.

### 3.3 Coordinate model (Kociemba's solver coords)

Three integers: `twist` (0..2186), `flip` (0..2047), `slice` (0..494). Used
inside the two-phase search; opaque to LLMs. Exposed for agents implementing
their own IDA*; not a default reasoning surface.

### 3.4 Color matrix per face (6×3×3)

Six 3×3 arrays, one per face, color letters (`W Y G B O R`) row-major.
Directly addressable (`state.U[2][2]`); renders to a grid trivially.
Color-addressed not piece-addressed; cross-face adjacency must be inferred.

### 3.5 ASCII net (unfolded cross)

Classic unfolded layout, F in the center, U above, D below, L/R/B in a row.

- **Solved:**

```
        W W W
        W W W
        W W W

O O O   G G G   R R R   B B B
O O O   G G G   R R R   B B B
O O O   G G G   R R R   B B B

        Y Y Y
        Y Y Y
        Y Y Y
```

- **Strengths.** Most LLMs read this fluently. Five of six face-adjacencies preserved physically.
- **Weaknesses.** U-top↔B-top, D-bottom↔B-bottom, L-left-col↔B-right-col are broken. Token-heavy.

### 3.6 Unicode net with color blocks

Same layout, emoji squares (🟥🟦🟩🟨🟧⬜) or ANSI-colored blocks. Halves
output width; emoji tokenization varies wildly across models, often hurting
accuracy versus the ASCII letter form.

### 3.7 Structured JSON

`{faces: {U: ..., R: ..., ...}, solved: bool, facelet: str, ...}`.
Self-describing, schema-validated, easy for tool-using agents. Token-heavy;
no inherent visual cue.

### 3.8 Move sequence from solved (derived)

Single string of moves that produces the state from solved. **S1** = `R U R' U'`.
Preserves the recipe; not unique unless reduced via a solver. Lossy as a
"current state" answer — caller must apply the moves to see it.

---

## 4. Move Notation

### 4.1 Face turns (WCA base set)

| Symbol             | Meaning      | Effect                                  |
|--------------------|--------------|-----------------------------------------|
| `U` / `U'` / `U2`  | Up           | 90° CW / CCW / 180° viewed from above   |
| `D` / `D'` / `D2`  | Down         | analogous, viewed from below            |
| `F` / `F'` / `F2`  | Front        | viewed from the front                   |
| `B` / `B'` / `B2`  | Back         | viewed from the back                    |
| `L` / `L'` / `L2`  | Left         | viewed from the left                    |
| `R` / `R'` / `R2`  | Right        | viewed from the right                   |

### 4.2 Wide moves (2-layer)

| WCA  | Singmaster | Meaning                  |
|------|------------|--------------------------|
| `Uw` | `u`        | U face + E-slice         |
| `Dw` | `d`        | D face + E-slice         |
| `Fw` | `f`        | F face + S-slice         |
| `Bw` | `b`        | B face + S-slice         |
| `Lw` | `l`        | L face + M-slice         |
| `Rw` | `r`        | R face + M-slice         |

### 4.3 Slice moves & rotations

| Symbol          | Axis                | Direction follows |
|-----------------|---------------------|-------------------|
| `M`             | L↔R middle slice    | `L`               |
| `E`             | U↔D equator         | `D`               |
| `S`             | F↔B standing        | `F`               |
| `x` / `y` / `z` | whole-cube rotation | `R` / `U` / `F`   |

All accept `'` and `2`. WCA scrambles use only §4.1; speedcubing algorithms
use the full set. Our tools accept the full set on input and normalize to
WCA face-turns on output unless `extended=true`.

---

## 5. Canonical Internal Form

**Pick:** the **Kociemba facelet string** (54-char URFDLB) as the canonical
state over the wire. The cube engine lives at
[`packages/cube/src/cube/state.py`](../packages/cube/src/cube/state.py) —
`CubeState` (Pydantic) wraps the facelet string with validation.

**Why facelet canonical.**

- Zero-cost interop with every solver library.
- Compact; fits one line of any log.
- Deterministic hashing / equality — byte compare.
- Already the shape agents recognize from public material.

A cubie-model parallel form may join later for cheap move application and
legality checks; until then, moves are applied as facelet permutations
(see `packages/cube/src/cube/moves.py`) and `kociemba` is invoked for solves
(`packages/cube/src/cube/solver.py`).

---

## 6. API Surface

Every MCP tool that returns cube state accepts:

```
representation: "facelet" | "cubie" | "coord" | "matrix" | "ascii" | "unicode" | "json" | "moves"
```

Default: `"ascii"` — best-tested format across the model range. An LLM that
wants the compact canonical form requests `"facelet"` explicitly.

| Tool call                                               | Returns                                                |
|---------------------------------------------------------|--------------------------------------------------------|
| `get_state(representation="facelet")`                   | `{"state": "UUUUU...B"}`                               |
| `get_state(representation="cubie")`                     | `{"cp": [...], "co": [...], "ep": [...], "eo": [...]}` |
| `get_state(representation="ascii")`                     | unfolded-cross text net                                |
| `apply_moves(moves="R U R' U'", representation="json")` | structured JSON of the new state                       |

Tools live in [`packages/mcp_server/src/mcp_server/tools.py`](../packages/mcp_server/src/mcp_server/tools.py).
Return-shape invariant: every `representation` except `"moves"` is a
full-fidelity state; round-tripping through any two is the identity.

A `RUBIKS_DEFAULT_REPRESENTATION` env var overrides the default per
deployment.

---

## 7. Conversions (star topology)

All conversions go through the canonical facelet form — never N×N. Each
conversion is a pure function with a property-test pairing it against its
inverse; no conversion calls another conversion directly. Conversions live
alongside `CubeState` in the `cube` package.

---

## 8. Open Questions

- **Cubie model exposure.** Hide raw `cp/co/ep/eo` behind piece-addressed queries (`get_corner("UFR")`) or expose directly under `representation="cubie"`? Leaning expose-only-on-request.
- **Default representation.** `"ascii"` for safety; consider `"facelet"` for self-declared frontier agents.
- **Scramble notation scope.** Preserve wide/slice/rotation on input, normalize to WCA on output unless `extended=true`.
- **Legality validation.** Validate well-formed at the API boundary; defer reachability checks to the solver.
- **Moves-as-representation latency.** Full solve up to ~50 ms — cache by facelet (small LRU) when `representation="moves"` becomes hot.
- **Color-blind palettes.** Out of scope; revisit on user request.
