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
from pathlib import Path
from typing import Any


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


__all__ = ["atomic_write_json", "new_id"]
