# Algorithms

A flat reference card. Every algorithm used in the project's
beginner-method solving guide ([solving/](./solving/)) lives here, in
one place, with the same shape: name, sequence, what it cycles, when
to use it, a small diagram of just the affected pieces. For the
overall solving plan that ties them together, start at
[solving/00-overview.md](./solving/00-overview.md).

Conventions for the diagrams in this file:

- Pieces are named by cubicle (`UFR`, `UF`, etc. — see
  [state-format.md](./state-format.md#4-edge--corner-coordinates)).
- A bracketed sticker like `[U]` shows "the U-face sticker of the
  named piece is here." `[U/F/R]` for a corner reads
  "U-color faces U, F-color faces F, R-color faces R" — i.e.
  correctly oriented in its slot.
- `?` means "don't-care for this diagram" (other parts of the cube
  also move; we're highlighting the pieces this algorithm targets).
- All sequences assume canonical orientation (white on top, green
  in front) **unless** the algorithm's `From:` row says otherwise.

---

## §1. Sexy move (R U R' U')

```
R U R' U'
```

**What it does.** A 6-cycle on the UFR corner and a few neighbors.
Applied 6 times, returns to identity. Applied once, it pulls the
UFR corner down into the D layer, then back up — rotating it on
the way and disturbing the F2L slot just enough to insert.

**When to use it.**

- **White-corner insert** when the target corner is in the U layer
  *above* its destination slot and its white sticker faces
  outward (toward F or R). One sexy lands it. See
  [solving/02-white-corners.md](./solving/02-white-corners.md).
- **Building block** for last-layer algs (sune, antisune, OLL).

**Effect.**

```
   BEFORE                       AFTER
                                 (UFR corner is now in slot,
   UFR corner sits above         white-down, F-color on F,
   slot UFR with white facing    R-color on R)
   right
       ┌───────┐                     ┌───────┐
   U   │ ? ? ? │                 U   │ ? ? ? │
       │ ? U ? │                     │ ? U ? │
       │ ? ? [R]│  ← white here       │ ? ? [U]│  ← white now up
       └───────┘                     └───────┘
       ┌───────┐                     ┌───────┐
   F   │ ? ? [U]│                 F   │ ? ? [F]│
       │ ? F ? │                     │ ? F ? │
       │ ? ? ? │                     │ ? ? ? │
       └───────┘                     └───────┘
```

**Move count.** 4 quarter-turns.

**Mirror partner.** `L' U' L U` — same effect on the UFL corner. See
§2.

---

## §2. Mirror sexy (L' U' L U)

```
L' U' L U
```

**What it does.** Sexy reflected across the F-axis. Inserts a
corner that's sitting above its UFL slot with white facing
outward toward L or F.

**When to use it.** When a sexy on the right would require a
wasteful setup; if the corner is already on the left, this avoids
the round-trip rotation. Symmetric counterpart of §1.

**Effect.** Same cycle-shape as sexy, mirrored. The UFL corner
ends up correctly oriented in slot UFL.

---

## §3. Edge-drop family (F2 / R2 / L2 / B2)

```
F2     R2     L2     B2
```

**What they do.** Each is a single 180° turn of an outer face. Each
is its **own inverse** (involution): two applications return to the
starting state. A 180° turn swaps two pairs of edges (and two
pairs of corners) on that face — orientation is unchanged because
half turns don't twist pieces.

| Move | Edge swaps | Corner swaps |
|------|------------|--------------|
| `F2` | UF ↔ DF, FL ↔ FR | UFL ↔ DFR, UFR ↔ DFL |
| `R2` | UR ↔ DR, FR ↔ BR | UFR ↔ DBR, UBR ↔ DFR |
| `L2` | UL ↔ DL, FL ↔ BL | UFL ↔ DBL, UBL ↔ DFL |
| `B2` | UB ↔ DB, BL ↔ BR | UBL ↔ DBR, UBR ↔ DBL |

(Verified by `apply_moves` against a solved cube; only edges/corners
on the named face move.)

**When to use them in the cross.** Convention in this project:
**white face on D**, so we're building the cross *into* the D layer
from above.

If a white edge is sitting in the **U layer** with its white sticker
facing **down** (toward the cube's interior, visible at the U-face
position) and the side-color sticker matching the side center, a
single half-turn drops it into D:

| Set up at | Side color matches | Move |
|-----------|--------------------|------|
| UF        | F-center (green)   | `F2` |
| UR        | R-center (red)     | `R2` |
| UL        | L-center (orange)  | `L2` |
| UB        | B-center (blue)    | `B2` |

The edge ends up correctly placed in DF / DR / DL / DB — white on
D, side-color on its side center.

See [solving/01-white-cross.md](./solving/01-white-cross.md) for the
full cross-building recipe.

---

## §4. Sune (R U R' U R U2 R')

```
R U R' U R U2 R'
```

**What it does.** Orients three corners of the U layer so all four
have the U-color (yellow) facing up — given exactly one corner is
already correctly oriented and the three "wrong" ones twist
clockwise relative to that anchor.

**When to use it.** Last-layer corner orientation, when looking down
at U you see exactly **one** corner with U-color on top and **three**
that are still misoriented. Position the cube so the correctly-
oriented corner sits at **UFL** (the "head" of the fish, with the
fish pointing toward UBR).

(Verified mechanically: `Sune(AntiSune(solved)) == solved`, and
`AntiSune(solved)` has its lone U-oriented corner at UFL.)

**Effect.**

```
   BEFORE (look at U face from above; B at top, F at bottom)

        [ ] [ ] [ ]      ← UBL, UB, UBR (UB corner not shown)
        [ ] [U] [ ]
        [U] [ ] [ ]      ← UFL is the lone correct corner
   F ────────────

   Yellow faces up only at UFL. The other three U-corners need
   a single Sune to land them.

   AFTER

        [U] [U] [U]
        [U] [U] [U]
        [U] [U] [U]

   All four U-corners now show U on top.
```

**Move count.** 7.

---

## §5. Antisune (R U2 R' U' R U' R')

```
R U2 R' U' R U' R'
```

**What it does.** Sune's mirror partner. Same configuration as sune
but the three "wrong" U-corners twist CCW instead of CW. Position
the anchor at UBR.

**Recognition.** Single yellow on top + three yellows facing
outward in a CCW pattern. If sune fails to fix the orientation,
antisune is what you wanted.

---

## §6. Middle-layer edge insert — right (U R U' R' U' F' U F)

```
U R U' R' U' F' U F
```

**What it does.** Takes an edge currently in the U layer and slots
it into the **FR cubicle** (front-right of the middle layer) with
correct orientation.

**When to use it.** Setup: rotate the U layer until the target
edge is at UF with its **F-color** (the side that should end up
facing front) facing front. Then the F-color points at F (matching
F-center) and the U-color points up — the algorithm inserts it down
into FR.

**Effect.**

```
   BEFORE                          AFTER
   target edge at UF,              target edge in FR slot,
   F-side matches F-center,        F-side facing F,
   other side faces U              other side facing R

         ┌───────┐                       ┌───────┐
     U   │ ? [U]?│                   U   │ ? ? ? │
         │ ? U ? │                       │ ? U ? │
         │ ? ? ? │                       │ ? ? ? │
         └───────┘                       └───────┘
         ┌───────┐                       ┌───────┐
     F   │ ? [F] ?│                  F   │ ? ? [F]│
         │ ? F ? │                       │ ? F ? │
         │ ? ? ? │                       │ ? ? ? │
         └───────┘                       └───────┘
```

**Move count.** 8. Memorize as: "U R U' R' (sexy on the right) then
U' F' U F (mirror sexy with F instead of L)."

---

## §7. Middle-layer edge insert — left (U' L' U L U F U' F')

```
U' L' U L U F U' F'
```

**What it does.** §6 mirrored. Inserts an edge from the U layer
into **FL**.

**When to use it.** The target edge is at UF with its F-color
facing F — but the *other* color belongs on L (not R). Rotate the
U layer so this is the case, then run.

---

## §8. T-perm (R U R' U' R' F R2 U' R' U' R U R' F')

```
R U R' U' R' F R2 U' R' U' R U R' F'
```

**What it does.** Last-layer permutation. Cycles **(UFR UBR)(UR UL)**
— swaps two adjacent corners on the right side and two opposite
edges across the top. Everything else stays put.

(Verified mechanically against the project's `apply_moves`: applied
to a solved cube, exactly UFR↔UBR and UR↔UL move; T-perm² returns
to identity.)

**When to use it.** The U layer is fully oriented (yellow on top
everywhere). The two **left-side** corners (UFL and UBL) are home —
their side stickers form the matching "headlights" on the L face.
The right-side corners (UFR and UBR) are swapped, and the
left-right edges (UL and UR) are also swapped.

**Setup.** Position the cube so the matching corner pair (the
"headlights") is on the **left**. UFL and UBL must show the same
L-color side sticker before you fire.

**Effect.**

```
   BEFORE (U face viewed from above)         AFTER

   B ─────                                   B ─────
   [ok][?? ][bad]                             [ok][ok][ok]
   [ok][ok][?? ]   ← UR ↔ UL swap              [ok][ok][ok]
   [ok][?? ][bad]   UFR ↔ UBR swap            [ok][ok][ok]
   F ─────                                   F ─────

   Left column (UFL, UL, UBL) is correct.   All four corners and
   Right column has the corner swap;        edges home.
   UR and UL are also swapped.
```

The corners involved are at UFR and UBR (right-side adjacent pair);
the edges are at UR and UL (opposite ends across U).

**Move count.** 14.

---

## §9. Y-perm (F R U' R' U' R U R' F' R U R' U' R' F R F')

```
F R U' R' U' R U R' F' R U R' U' R' F R F'
```

**What it does.** Last-layer permutation. Cycles **(UFR UBL)(UL UB)**
— diagonal corner swap of UFR/UBL plus adjacent edge swap of UL/UB.
Everything else stays put.

(Verified mechanically against `apply_moves`: applied to a solved
cube, exactly UFR↔UBL and UL↔UB move; Y-perm² returns to identity.)

**When to use it.** Two corners diagonally opposite each other are
swapped, and two adjacent edges (sharing the UBL corner) are also
swapped.

**Setup.** Position the cube so the home-corner pair is on the
**other** diagonal: UFL and UBR are home; UFR and UBL are swapped.
The home edges sit at UF and UR; the swapped pair is UL/UB.

**Effect.**

```
   diagonal corner swap:  UFR ↔ UBL
   adjacent edge swap:    UL  ↔ UB
   home corners:          UFL, UBR
   home edges:            UF, UR
```

After Y-perm from this setup: all four corners home, all four
edges home, U-layer orientation untouched.

**Move count.** 17.

---

## §10. Composition reference

For the full solving sequence and which algorithm fires when, see:

- [solving/00-overview.md](./solving/00-overview.md) — pipeline
- [solving/01-white-cross.md](./solving/01-white-cross.md) — uses §3
- [solving/02-white-corners.md](./solving/02-white-corners.md) — uses §1, §2
- [solving/03-middle-edges.md](./solving/03-middle-edges.md) — uses §6, §7
- [solving/04-yellow-cross.md](./solving/04-yellow-cross.md) — uses a sub-sequence of §1
- [solving/05-yellow-corners.md](./solving/05-yellow-corners.md) — uses §4, §5
- [solving/06-permute-last-layer.md](./solving/06-permute-last-layer.md) — uses §8, §9

---

## §11. Verifying an algorithm

Anything in this file can be checked against the project's solver
without leaving the CLI:

```bash
python -c "
from cube import state, moves
s = state.solved_facelet()
for alg in ['R U R\\' U\\'', 'R U R\\' U R U2 R\\'']:
    print(alg, '→', moves.apply_moves(s, alg))
"
```

If a sequence claims to be a 6-cycle (sexy), six applications must
return to the solved state. This is the cheapest sanity check
available; use it before trusting any algorithm in this card.
