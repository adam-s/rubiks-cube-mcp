"""Resolve and expand `${include:...}` references against `docs/rubiks/`.

Single source of truth for cube content lives at the repo's
`docs/rubiks/` tree. Agent prompt bodies (in `PromptStore`) and the
hardcoded default prompts can embed `${include:shared/notation.md}`
markers; `expand(body)` substitutes the file contents at runtime so
the dashboard's Docs view and the agent's prompt always render from
the same source.

Path resolution walks up from this file until it finds a
`docs/rubiks/` directory, anchoring to the repo root rather than any
package install location. This is a local-dev tool; if it ever ships
as a wheel, switch to `importlib.resources` and ship `docs/rubiks/`
as package data.
"""

from __future__ import annotations

import re
from pathlib import Path

INCLUDE_RE = re.compile(r"\$\{include:([^}]+)\}")
_MAX_DEPTH = 4


class IncludeError(ValueError):
    """Bad include reference (path traversal, missing file, depth exceeded)."""


def docs_root() -> Path:
    """Locate `<repo>/docs/rubiks/` by walking up from this file.

    Cached lookup unnecessary — this is called O(1) per agent run.
    """
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "docs" / "rubiks"
        if candidate.is_dir():
            return candidate
    raise IncludeError(
        f"could not locate docs/rubiks/ above {here}; "
        "is the docs tree present in this checkout?"
    )


def read(rel_path: str) -> str:
    """Read a file under `docs_root()` by its relative path.

    Rejects absolute paths, `..` segments, and anything that resolves
    outside the docs root. Trims trailing newline so includes compose
    cleanly when they're the last line of an enclosing block.
    """
    if not rel_path or not isinstance(rel_path, str):
        raise IncludeError(f"include path must be a non-empty string: {rel_path!r}")
    rel = rel_path.strip()
    if rel.startswith("/") or rel.startswith("\\"):
        raise IncludeError(f"include path must be relative: {rel_path!r}")
    if ".." in Path(rel).parts:
        raise IncludeError(f"include path may not contain '..': {rel_path!r}")

    root = docs_root()
    target = (root / rel).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError as e:
        raise IncludeError(
            f"include path escapes docs root: {rel_path!r}"
        ) from e
    if not target.is_file():
        raise IncludeError(f"include target not found: {rel_path!r} ({target})")

    text = target.read_text("utf-8")
    return text.rstrip("\n")


def expand(body: str, *, _depth: int = 0) -> str:
    """Recursively substitute every `${include:rel/path.md}` marker.

    Depth-bounded to catch accidental cycles. Each top-level call
    resets the depth counter; nested calls increment.
    """
    if _depth > _MAX_DEPTH:
        raise IncludeError(
            f"include depth exceeded {_MAX_DEPTH}; cycle in includes?"
        )
    if not body or "${include:" not in body:
        return body

    def _sub(match: re.Match[str]) -> str:
        return expand(read(match.group(1)), _depth=_depth + 1)

    return INCLUDE_RE.sub(_sub, body)


__all__ = ["docs_root", "read", "expand", "IncludeError", "INCLUDE_RE"]
