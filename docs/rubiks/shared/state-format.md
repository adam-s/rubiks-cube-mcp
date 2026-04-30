# State Format

How cube state is rendered as text in this project, and how to read
the indices when an algorithm or worked example refers to a specific
sticker.

---

## 1. The canonical string

State on the wire is the **Kociemba 54-character facelet string**:

```
UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB
```

54 characters, 9 per face, in the face order **U R F D L B** —
"URFDLB". Each character is the *face letter of the center matching
the sticker's color* (so U-face stickers on a solved cube show `U`,
R-face stickers show `R`, etc.).

This is the format `apply_moves`, `solve_hint`, and every solver
library in our stack consumes. See
[../cube-representations.md](../cube-representations.md#23-kociemba-facelet-string-the-interop-standard)
for the formal spec.

---

## 2. Index diagram

Within each face, indices run row-major from the top-left corner
when looking at that face in canonical orientation (white up, green
front). Faces in the unfolded net:

```
             |  0  1  2 |
             |  3  4  5 |   ← U (face letter U; center = idx 4)
             |  6  7  8 |

 36 37 38   18 19 20    9 10 11   45 46 47
 39 40 41   21 22 23   12 13 14   48 49 50    ← L  F  R  B
 42 43 44   24 25 26   15 16 17   51 52 53

             | 27 28 29 |
             | 30 31 32 |   ← D (center = idx 31)
             | 33 34 35 |
```

Centers at indices **4, 13, 22, 31, 40, 49**. All five other
indices on each face name a sticker that moves under face turns.

---

## 3. The pretty-print net

`get_state(representation="ascii")` returns this human-readable
unfolded form:

```
        U U U
        U U U
        U U U

L L L   F F F   R R R   B B B
L L L   F F F   R R R   B B B
L L L   F F F   R R R   B B B

        D D D
        D D D
        D D D
```

(That's the solved state. Each letter shows the face the sticker
*belongs* to — equivalently, the color of the matching center.)

When stating problems and solutions in this project, this layout is
canonical:

- **U above F**, **D below F**, **L F R B in a row**.
- Whitespace separates faces.
- A sticker in the wrong place shows the letter of the *face it's
  currently displaying*, not where it should be.

Three face adjacencies are visually broken in this net (U-top↔B-top,
D-bottom↔B-bottom, L-leftcol↔B-rightcol). Live with it; it's the
clearest 2D layout we have.

---

## 4. Edge & corner coordinates

Edges and corners are addressed by the faces they touch.

### Corners (8)

| Name  | Faces touched | Stickers (face order)         |
|-------|---------------|--------------------------------|
| `UFR` | U, F, R       | U-bottomright, F-topright, R-topleft   |
| `UFL` | U, F, L       | U-bottomleft, F-topleft, L-topright    |
| `UBR` | U, B, R       | U-topright, B-topleft, R-topright      |
| `UBL` | U, B, L       | U-topleft, B-topright, L-topleft       |
| `DFR` | D, F, R       | D-topright, F-bottomright, R-bottomleft|
| `DFL` | D, F, L       | D-topleft, F-bottomleft, L-bottomright |
| `DBR` | D, B, R       | D-bottomright, B-bottomleft, R-bottomright |
| `DBL` | D, B, L       | D-bottomleft, B-bottomright, L-bottomleft  |

The convention: name corners by the three faces they sit at, U-or-D
first, then F-or-B, then L-or-R. `UFR` reads "the up-front-right
corner."

### Edges (12)

| Name | Faces |    | Name | Faces |
|------|-------|----|------|-------|
| `UF` | U, F  |    | `DF` | D, F  |
| `UR` | U, R  |    | `DR` | D, R  |
| `UB` | U, B  |    | `DB` | D, B  |
| `UL` | U, L  |    | `DL` | D, L  |
| `FR` | F, R  |    | `FL` | F, L  |
| `BR` | B, R  |    | `BL` | B, L  |

Same rule: U/D first if present, then F/B, then L/R.

---

## 5. From coordinate to facelet index

To resolve a piece-coordinate to specific facelet indices, walk the
index diagram in §2.

**Example.** `UFR` (the up-front-right corner) has stickers at:

- U-face index `8` (bottom-right of U)
- F-face index `20` (top-right of F)  ← (face F starts at 18)
- R-face index `9`  (top-left of R)   ← (face R starts at 9)

**Example.** `UF` (the up-front edge) has stickers at:

- U-face index `7`
- F-face index `19`

In a solved string those positions show `U`/`F` etc. matching the
center colors. After scrambling, they show whichever color got
permuted in.

---

## 6. Reading "this corner is at U-face index 8"

When a worked example or failure-mode note says

> the white-blue-red corner is at U(8), F(20), R(9)

it means: the **piece** that should end up at `UFR` (white face up,
red face right, blue is wrong here — that's `UBR`'s blue, but you
get the idea) is currently sitting in the `UFR` cubicle. Its three
stickers are visible at facelet indices 8, 20, and 9 — read those
characters from the facelet string to learn its current orientation.

The cubicle (the slot in space) is fixed; the **piece** in the
cubicle changes under moves.

---

## 7. Common errors when indexing

- **Counting from the wrong corner.** Always row-major *from the
  top-left of the face viewed in canonical orientation*. The U face
  is viewed from above with B at the top and F at the bottom, so
  U(0) is the corner that touches B and L.
- **Confusing piece-name with cubicle-name.** `UFR` is both a name
  for the cubicle (a fixed location in space) and the piece *that
  belongs there* (the white-green-red corner). When the cube is
  scrambled, "the UFR piece" and "the piece at UFR" can mean
  different things — most docs use "UFR" for the cubicle and refer
  to misplaced pieces by their colors.
- **Mirror error on U vs D.** The U face is viewed from above; the
  D face is viewed from below. If you read D as if you're looking
  through it from above, its rotation appears reversed. Treat
  D-face indices as if you've flipped the cube to put D on top.

---

## 8. Cross-references

- Notation for moves that rearrange these indices:
  [notation.md](./notation.md).
- The full algorithm reference using these coordinates:
  [algorithms.md](./algorithms.md).
- How `cube-representations.md` defines the canonical string:
  [../cube-representations.md](../cube-representations.md#23-kociemba-facelet-string-the-interop-standard).
