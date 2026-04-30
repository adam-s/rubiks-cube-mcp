# Notation

The standalone reference for every move symbol used across this
project's docs, prompts, and tools. Singmaster notation, WCA
conventions. If a symbol appears anywhere in this repo and isn't on
this page, it's a bug — file it.

---

## 1. Faces

Six faces, one letter each.

| Letter | Face  | Color (canonical orientation) |
|--------|-------|-------------------------------|
| `U`    | Up    | White                         |
| `D`    | Down  | Yellow                        |
| `F`    | Front | Green                         |
| `B`    | Back  | Blue                          |
| `L`    | Left  | Orange                        |
| `R`    | Right | Red                           |

Centers are fixed: the white center is *always* the U-face center, no
matter how the cube is rotated relative to the reader. A face is
"solved" when its nine stickers match its center. See
[mental-model.md](./mental-model.md) for why.

Canonical orientation: white on top, green in front (WCA). All
diagrams in this repo assume this orientation unless a `Setup`
section says otherwise.

---

## 2. Face turns

The base set, 18 moves total.

| Bare         | Prime           | Double          |
|--------------|-----------------|-----------------|
| `U` (90° CW) | `U'` (90° CCW)  | `U2` (180°)     |
| `D` (90° CW) | `D'` (90° CCW)  | `D2` (180°)     |
| `F` (90° CW) | `F'` (90° CCW)  | `F2` (180°)     |
| `B` (90° CW) | `B'` (90° CCW)  | `B2` (180°)     |
| `L` (90° CW) | `L'` (90° CCW)  | `L2` (180°)     |
| `R` (90° CW) | `R'` (90° CCW)  | `R2` (180°)     |

**Direction is *viewed from outside* that face.** `R` rotates the
right slice clockwise *as seen looking at the right face*. From the
top, `R` moves the front-right column upward; from the front, `R`
moves the right column away from you. Get this wrong and every
algorithm misfires — see the failure-mode note in
[../ai/agent-playbook.md](../ai/agent-playbook.md#1-u-face-indexing-mirror-error).

`'` (prime, sometimes written `i` in code) = inverse = CCW.
`2` = half turn (its own inverse — `R2 == R2'`).

WCA scrambles use only this 18-move set.

---

## 3. Wide moves (two layers)

Turn the named face *and* the slice immediately behind it. Two
notations exist for the symbol set — but **note**: as of this
writing, the project's `apply_moves` accepts only the 18 base
face turns from §2 (`U U' U2`, `D D' D2`, `R R' R2`, `L L' L2`,
`F F' F2`, `B B' B2`). Wide / slice / rotation moves below are
documented for *reading* algorithms from external sources;
they're not yet on the input wire. Pre-process with the
equivalence to the right-hand column before sending to our tools.

| WCA  | Lowercase | Equivalent       |
|------|-----------|------------------|
| `Uw` | `u`       | `U` + `E'`       |
| `Dw` | `d`       | `D` + `E`        |
| `Fw` | `f`       | `F` + `S`        |
| `Bw` | `b`       | `B` + `S'`       |
| `Lw` | `l`       | `L` + `M`        |
| `Rw` | `r`       | `R` + `M'`       |

Wide moves carry the `'` and `2` modifiers (`Rw'`, `r2`, etc.). Used
mostly in last-layer permutation algs and orientation tricks.

---

## 4. Slice moves

A single middle slice, no faces.

| Symbol | Slice   | Direction follows |
|--------|---------|-------------------|
| `M`    | between L and R | the `L` direction (top moves toward F) |
| `E`    | between U and D | the `D` direction (front moves toward L) |
| `S`    | between F and B | the `F` direction (top moves toward R) |

`M`, `E`, `S` all accept `'` and `2`. M-slice moves show up in edge
flips and certain last-layer algs; E and S are rare in beginner
methods.

---

## 5. Cube rotations

The whole cube turns. Centers move, no piece's relationship to
another changes. Used to set up an algorithm from a different face
without rewriting it.

| Symbol | Axis              | Direction follows |
|--------|-------------------|-------------------|
| `x`    | through L↔R       | `R`  (front goes to top) |
| `y`    | through U↔D       | `U`  (front goes to left) |
| `z`    | through F↔B       | `F`  (top goes to right) |

Rotations accept `'` and `2`. They are *not* moves on the cube
itself — they only change the reader's frame of reference. After
`y`, what was "Front" is now "Right." Algorithms written for one
face apply to any face by rotating to make the target face frontal.

---

## 6. Reading a sequence

Algorithms are written left-to-right and applied in that order. Each
token is one move; tokens are separated by whitespace.

```
R U R' U'    ←  R, then U, then R', then U'
```

This four-move sequence is the **sexy move** — see
[solving/02-white-corners.md](./solving/02-white-corners.md).

A `(R U R' U')3` (or `(R U R' U') x3`) means "do the bracketed
sequence three times." Six iterations of sexy returns the cube to
its starting state.

---

## 7. What we don't use

- **Rouxan / ZZ-style block notation** (`r U R'` mixed with cube
  rotations as separators) — not in this repo's algorithms.
- **Two-letter conjugates** like `[F: R U R' U']` — written out.
- **Color notation** for moves (`white-CW` etc.) — never. Always
  Singmaster.

---

## 8. Cross-references

- Authoritative move-table also lives in [../cube-representations.md](../cube-representations.md#4-move-notation).
- For the Kociemba facelet string + index diagram (the alphabet that
  `apply_moves` and `solve_hint` operate on), see
  [state-format.md](./state-format.md).
