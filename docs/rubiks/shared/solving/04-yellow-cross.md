# Stage 4 — Yellow Cross

Orient the four U-layer edges so their **D-color (yellow)
stickers all face up**. After this stage, the U face shows a
yellow `+` shape — the four edge stickers are yellow on top,
the four corners may still be misoriented.

---

## 1. The goal

```
   U face viewed from above:

      ?  D  ?
      D  D  D
      ?  D  ?
```

Where `D` = yellow (the D-color, since D is the down-face).
Corners (`?`) are not part of this stage.

The four edges are also still potentially in the wrong slot,
permutation-wise; we don't fix that until stage 7. Stage 4 is
strictly an **orientation** stage.

---

## 2. The one algorithm

A short sequence:

```
F R U R' U' F'
```

Six moves. This is a "front-sandwich" of sexy:

```
[F :  R U R' U'  : F']
 ↑   ↑              ↑
 F   sexy          F'
```

A conjugate around F. Read `[A : X]` as "A, X, A-inverse" — see
[../mental-model.md](../mental-model.md#6-setup-moves-and-conjugates).

---

## 3. The four cases

When you start stage 4, look at the U face from above. One of
four patterns is showing:

### Case A — Solved cross

```
   ?  D  ?
   D  D  D
   ?  D  ?
```

You're done. Skip to stage 5.

### Case B — Line ("L-line", but along F-B axis)

Two yellow edges on top, opposite each other, forming a horizontal
line:

```
   ?  ?  ?
   D  D  D     ← (line runs L-R)
   ?  ?  ?
```

Position the cube so the line runs **L–R** (use `U` / `U'` to
orient), then run the algorithm once. After: the L-shape (case
C) appears. Run the algorithm again from case C and you're at
the cross.

Faster: run the algorithm twice in a row (`F R U R' U' F' F R U R' U' F'`)
— some moves cancel: `F' F = identity`, so this reduces to
`F R U R' U' (R U R' U') F' = F R U R' U' R U R' U' F'`
(10 moves). Acceptable to either run twice or memorize the merged
form.

### Case C — L-shape ("L" or "elbow")

Two yellow edges adjacent (90° apart):

```
   D  ?  ?
   D  D  ?
   ?  ?  ?
```

Position the L so the two yellow edges are on the **B and L**
sides of the U face (i.e., the L points toward UFR). One
application of the algorithm transitions L → cross.

### Case D — Dot

Only the U center is yellow (no edges oriented):

```
   ?  ?  ?
   ?  D  ?
   ?  ?  ?
```

Run the algorithm three times: dot → L → line → cross. Or run
the merged 18-move sequence — most beginners just do
`(F R U R' U' F')` × 3 and accept the move count.

Faster path: since dot needs three runs, doing `(F R U R' U'
F') (F R U R' U' F')` takes you dot → line directly, then once
more dot → line → cross. Either way, three iterations.

---

## 4. Why these are the only cases

Edge-orientation in the U layer has 2^4 = 16 raw possibilities,
but parity constraints (you can't flip a single edge) cut it to
8. By symmetry of rotation (any of 4 U-positions), you collapse
to 4 essentially-distinct cases: solved, line, L, dot.

Memorizing one algorithm + a setup `U` rotation handles all 4.

---

## 5. Recognition tip

The trap is misidentifying the line vs the L from above. Look
at the **two yellow edges**:

- If they're at **opposite cubicles** (UF & UB, or UL & UR) →
  line.
- If they're at **adjacent cubicles** (UF & UR, etc.) → L.

The L's two-yellow setup *requires* setup-turning so the
non-yellow corner of the L (the empty quadrant) sits at UFR.
Easier mnemonic: the yellow stickers should look like a `⌐`
shape opening toward you.

---

## 6. Common failure modes

1. **Wrong setup orientation.** The line *must* run L-R (or
   F-B — depends on which orientation you call "the line"). If
   it runs F-B, one application leaves the cube in case C, not
   solved-cross. Re-recognize.

2. **Running F R U R' U' F' from a non-cross start state.**
   It's the only algorithm in this stage; don't substitute the
   plain sexy. The F-conjugation is what makes it
   D-layer-preserving.

3. **Stopping after one application.** The algorithm fires once
   per case-step; don't expect dot → cross in one shot.

---

## 7. Success check

`progress_score` after stage 4: ~0.75. The U face shows a
yellow plus sign. Corners may still be wrong (orientation and
position). Edges may still be in wrong slots.

---

## 8. Next: yellow corners

Orient the four U-corners so their yellow stickers face up.
See [05-yellow-corners.md](./05-yellow-corners.md).
