# Getting Started

For someone who has never solved a Rubik's cube. The agent docs
assume comfort with notation; this page closes that gap so you
can read the rest of the site (and follow along when an agent
solves a cube on screen).

---

## 1. The cube is six faces of nine stickers

A 3×3×3 Rubik's cube has six faces, each made of nine
stickers. The center sticker of each face is fixed — it doesn't
move when you turn other faces. Around it are 4 edge stickers
and 4 corner stickers.

Three kinds of pieces live on the cube:

- **Centers** (6) — one sticker each, fixed.
- **Edges** (12) — two stickers each, on two adjacent faces.
- **Corners** (8) — three stickers each, on three faces meeting
  at a corner.

A solved cube has all 9 stickers on each face matching its
center color. We use **white-on-top, green-in-front** as the
canonical orientation.

```
            white face on top
            ┌────────────┐
            │  W  W  W   │
            │  W  W  W   │
            │  W  W  W   │
            └─┬──────────┘
              │
   orange  ←  green (front)  →  red
              │
              yellow face on bottom
              (blue is on the back)
```

---

## 2. The vocabulary of moves

Every face has a one-letter name:

- **U** = Up (white)
- **D** = Down (yellow)
- **F** = Front (green)
- **B** = Back (blue)
- **L** = Left (orange)
- **R** = Right (red)

A bare letter — e.g., `R` — means "rotate that face 90°
clockwise, *as you look at the face from outside*." A prime
(`R'`) means counter-clockwise. A `2` (`R2`) means 180°.

So a sequence like

```
R U R' U'
```

reads "rotate the right face clockwise, then the top face
clockwise, then the right face back, then the top face back."

**Centers don't move under face turns** — they only spin in
place. So white is *always* on top once you've oriented the
cube; the moves never bring white to the front (only quarter-
turn cube-rotations do, and we don't use those much).

For the full notation reference: [../shared/notation.md](../shared/notation.md).

---

## 3. The solving method we use

This project's agents use the **layer-by-layer (LBL)** beginner
method. It works in seven stages, each adding one piece-class
to the solved part:

1. White cross.
2. White corners (now the entire bottom layer is solved).
3. Middle-layer edges (now the bottom two layers are solved).
4. Yellow cross (top edges oriented).
5. Yellow corners (top corners oriented; whole top is yellow).
6. Permute corners (top corners in the right slots).
7. Permute edges (top edges in the right slots → solved).

See the overview at
[../shared/solving/00-overview.md](../shared/solving/00-overview.md).

This is *not* the fastest method — speedcubers use **CFOP** or
**Roux**. LBL trades move-count for a small algorithm
vocabulary. The agents we run can hold its 9-or-so algorithms
in working memory; they couldn't memorize CFOP's ~80.

---

## 4. The first algorithm to know: sexy

```
R U R' U'
```

Yes, that's its real name. Six applications return any solved
cube to solved (it's a 6-cycle). Used to insert white corners
in stage 2.

For now, all you need to know is:

- It moves the **upper-front-right corner** down into the
  bottom layer, twists it, brings it back up.
- One application "swaps and twists" — handy for taking a
  misoriented corner, fixing it.
- See [../shared/algorithms.md](../shared/algorithms.md#1-sexy-move-r-u-r-u).

---

## 5. The notation cheatsheet

| Symbol | Means                              |
|--------|------------------------------------|
| `U`    | Up face, 90° CW (viewed from above) |
| `U'`   | Up face, 90° CCW                    |
| `U2`   | Up face, 180°                       |
| `R`    | Right face, 90° CW (from the right) |
| `R'`   | Right face, 90° CCW                 |
| `R2`   | Right face, 180°                    |
| `F`/`B`/`L`/`D` | analogous, each face        |
| `x`/`y`/`z`     | rotate the *whole cube* (no piece moves relative to others) |

Capitalize. Apostrophe = inverse. `2` = half-turn.

Full table in [../shared/notation.md](../shared/notation.md).

---

## 6. What to read next

- The **mental model** — what a face turn actually does to
  pieces: [../shared/mental-model.md](../shared/mental-model.md).
- The **glossary** — every term you'll hit:
  [glossary.md](./glossary.md).
- The **first solving stage** — actually solve a cross:
  [../shared/solving/01-white-cross.md](../shared/solving/01-white-cross.md).

If you have a cube nearby, do stage 1 by hand once before
reading the rest. Two minutes; teaches more than ten pages.
