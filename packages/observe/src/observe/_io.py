"""Package-internal IO helpers shared across observe stores.

Underscore prefix signals package-internal: not re-exported from the package
`__init__`. Two formulas were duplicated across `workspaces.py`, `notes.py`,
`prompts.py`, and `agents.py`; both now live here.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write `payload` as compact JSON to `path` via temp + rename.

    Creates parent dirs as needed. The rename is atomic on POSIX, so a
    concurrent reader sees either the previous file or the new one — never
    a partial write.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def new_id() -> str:
    """Time-prefixed random id used by prompt and agent stores.

    Format: `<unix_seconds>-<16 hex chars>`. The time prefix gives natural
    chronological ordering when stable-sorted; the random suffix avoids
    collisions on simultaneous writes.
    """
    return f"{int(time.time())}-{secrets.token_hex(8)}"


def from_doc(cls: type[T], doc: dict[str, Any]) -> T:
    """Construct a frozen dataclass from an on-disk JSON dict, ignoring
    unknown keys. Lets us drop fields from a schema (e.g. `tags`) without
    crashing on JSON files written under the previous shape — the legacy
    keys are dropped on read, and the next write rewrites the file in the
    new shape. Without this, removing a field silently 404s every old
    record because `cls(**doc)` raises TypeError on the extra key.
    """
    if not is_dataclass(cls):
        raise TypeError(f"from_doc: {cls!r} is not a dataclass")
    valid = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in doc.items() if k in valid})


__all__ = ["atomic_write_json", "from_doc", "new_id"]
