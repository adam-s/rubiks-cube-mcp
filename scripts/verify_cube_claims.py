#!/usr/bin/env python3
"""Verify every cube-related claim in docs/, packages/, web/, and tests/.

Three checks:
  1. Facelet strings: every 54-char [URFDLB]+ run must be a *well-formed* cube
     state (length + charset + each face letter appears exactly 9 times).
  2. Move sequences: any line in a fenced ``` block (or inline `code`) that
     parses as Singmaster moves must apply cleanly to SOLVED.
  3. Round-trip claims: when a doc shows a move sequence labeled `SOLVED + <moves> = <facelet>`
     (or any "applied to SOLVED gives X" prose pattern), the facelet must match.

Exit non-zero on any failure. Designed to run via `make verify-cube` from repo root.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

# Boot the workspace cube package without uv-running (script lives outside packages/).
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "packages" / "cube" / "src"))

from cube import SOLVED, CubeState, apply_moves  # noqa: E402

SCAN_DIRS = ["docs", "packages", "web/src", "tests", "README.md", ".claude"]

FACELET_RE = re.compile(r"\b[URFDLB]{54}\b")

# A Singmaster token: face letter (with optional w for wide), optional ' or 2,
# OR a slice/rotation move. Conservative: only base 3x3 moves that our engine knows.
MOVE_TOKEN_RE = re.compile(r"^[URFDLB](?:'|2)?$")
MOVE_LINE_RE = re.compile(r"^[URFDLB' 2\t]+$")

FENCED_BLOCK_RE = re.compile(r"```[a-zA-Z0-9_-]*\n(.*?)```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")

# Round-trip claim: "SOLVED + R U R' = <54-char facelet>" or similar prose.
# Loosely: a move-list and a facelet adjacent on the same line, joined by =, →, gives, yields, produces.
ROUNDTRIP_RE = re.compile(
    r"(?:SOLVED|solved)\s*\+\s*([URFDLB' 2]+?)\s*(?:=|->|→|gives|yields|produces)\s*([URFDLB]{54})",
    re.IGNORECASE,
)

# Named-state pattern across a doc:
#   **S1** = `R U R' U'` applied to solved   (definition: name → moves)
#   **S1:** `<54-char facelet>`              (claim: name → facelet)
# Find both, pair by name, validate the round trip.
NAMED_DEF_RE = re.compile(
    r"\*?\*?(?P<name>[A-Z]\w*)\*?\*?\s*=\s*`?(?P<moves>[URFDLB' 2]+?)`?\s+applied\s+to\s+solved",
    re.IGNORECASE,
)
NAMED_CLAIM_RE = re.compile(
    # Matches: **S1:** `UULUU...` or **S1**: UULUU... or S1: UULUU... or S1 = UULUU...
    r"\*{0,2}(?P<name>[A-Z]\w*)\s*[:=]?\s*\*{0,2}\s*[:=]?\s*`?(?P<facelet>[URFDLB]{54})`?",
)


@dataclass
class Finding:
    path: Path
    line: int
    kind: str  # "facelet" | "moves" | "roundtrip"
    detail: str
    error: str


def well_formed(facelet: str) -> str | None:
    """Stricter than CubeState: enforce 9-of-each. Returns error string or None."""
    try:
        CubeState(facelet=facelet)
    except Exception as e:
        return str(e)
    counts = {f: facelet.count(f) for f in "URFDLB"}
    bad = {f: n for f, n in counts.items() if n != 9}
    if bad:
        return f"face counts off (expected 9 each): {bad}"
    return None


def parse_moves_or_skip(text: str) -> list[str] | None:
    """Tokenize a candidate move line. Returns tokens if all valid, else None."""
    text = text.strip()
    if not text:
        return None
    tokens = text.split()
    if not tokens:
        return None
    for tok in tokens:
        if not MOVE_TOKEN_RE.match(tok):
            return None
    return tokens


def iter_files() -> list[Path]:
    files: list[Path] = []
    for entry in SCAN_DIRS:
        p = REPO_ROOT / entry
        if not p.exists():
            continue
        if p.is_file():
            files.append(p)
            continue
        for ext in ("*.md", "*.py", "*.ts", "*.svelte"):
            files.extend(p.rglob(ext))
    # Skip caches & node_modules & build dirs even if rglob caught them.
    skip_parts = {"node_modules", "__pycache__", ".svelte-kit", "build", ".venv", "dist"}
    return [f for f in files if not skip_parts.intersection(f.parts)]


def check_facelets(path: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for m in FACELET_RE.finditer(text):
        s = m.group(0)
        # Skip: strings that are clearly the SOLVED constant decomposition like "U" * 9.
        if "*" in text[max(0, m.start() - 4) : m.start()]:
            continue
        err = well_formed(s)
        if err:
            line = text.count("\n", 0, m.start()) + 1
            findings.append(Finding(path, line, "facelet", s[:18] + "...", err))
    return findings


def check_moves(path: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    candidates: list[tuple[int, str]] = []

    # Fenced blocks: any block whose lines look like move sequences.
    for m in FENCED_BLOCK_RE.finditer(text):
        block_start = text.count("\n", 0, m.start()) + 1
        for offset, line in enumerate(m.group(1).splitlines(), start=1):
            if MOVE_LINE_RE.match(line) and line.strip():
                candidates.append((block_start + offset, line))

    # Inline code: only if it looks unambiguously like a move (short, all move tokens).
    for m in INLINE_CODE_RE.finditer(text):
        body = m.group(1).strip()
        # Avoid grabbing single face letters used as identifiers.
        if " " not in body:
            continue
        if MOVE_LINE_RE.match(body):
            line = text.count("\n", 0, m.start()) + 1
            candidates.append((line, body))

    for line, raw in candidates:
        tokens = parse_moves_or_skip(raw)
        if tokens is None:
            continue
        try:
            apply_moves(SOLVED, " ".join(tokens))
        except Exception as e:
            findings.append(Finding(path, line, "moves", " ".join(tokens), str(e)))
    return findings


def check_roundtrips(path: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for m in ROUNDTRIP_RE.finditer(text):
        moves = m.group(1).strip()
        claimed = m.group(2)
        line = text.count("\n", 0, m.start()) + 1
        try:
            actual = apply_moves(SOLVED, moves).facelet
        except Exception as e:
            findings.append(
                Finding(path, line, "roundtrip", f"{moves!r} -> ?", f"apply failed: {e}")
            )
            continue
        if actual != claimed:
            findings.append(
                Finding(
                    path,
                    line,
                    "roundtrip",
                    f"{moves!r}",
                    f"claimed {claimed[:18]}... but apply yields {actual[:18]}...",
                )
            )
    return findings


def check_named_states(path: Path, text: str) -> list[Finding]:
    """Pair `<name> = <moves> applied to solved` definitions with later `<name>: <facelet>` claims."""
    findings: list[Finding] = []
    defs: dict[str, tuple[int, str]] = {}
    for m in NAMED_DEF_RE.finditer(text):
        name = m.group("name")
        moves = m.group("moves").strip()
        line = text.count("\n", 0, m.start()) + 1
        defs[name] = (line, moves)
    if not defs:
        return findings
    for m in NAMED_CLAIM_RE.finditer(text):
        name = m.group("name")
        if name not in defs:
            continue
        facelet = m.group("facelet")
        # Skip the line where the def itself lives (avoids matching the def line as its own claim).
        line = text.count("\n", 0, m.start()) + 1
        def_line, moves = defs[name]
        if line == def_line:
            continue
        try:
            actual = apply_moves(SOLVED, moves).facelet
        except Exception as e:
            findings.append(
                Finding(path, line, "named", f"{name} ({moves!r})", f"apply failed: {e}")
            )
            continue
        if actual != facelet:
            findings.append(
                Finding(
                    path,
                    line,
                    "named",
                    f"{name} = {moves!r}",
                    f"facelet mismatch: claimed {facelet[:24]}..., engine yields {actual[:24]}...",
                )
            )
    return findings


def main() -> int:
    findings: list[Finding] = []
    n_files = 0
    for path in iter_files():
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        n_files += 1
        findings.extend(check_facelets(path, text))
        findings.extend(check_moves(path, text))
        findings.extend(check_roundtrips(path, text))
        findings.extend(check_named_states(path, text))

    if not findings:
        print(f"OK — scanned {n_files} files, no cube claim violations.")
        return 0

    by_file: dict[Path, list[Finding]] = {}
    for f in findings:
        by_file.setdefault(f.path, []).append(f)

    for path, group in sorted(by_file.items()):
        rel = path.relative_to(REPO_ROOT)
        print(f"\n{rel}")
        for f in group:
            print(f"  L{f.line:<5} [{f.kind}] {f.detail}")
            print(f"          → {f.error}")

    print(f"\n{len(findings)} violation(s) across {len(by_file)} file(s).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
