"""Environment fingerprint for run reproducibility.

Captured once at module-import time and inlined into `run_start.meta.env`
so future re-runs are diagnosable: which harness sha, which models.yaml
content hash, which mcp_server version, which Python, which platform.
"""

from __future__ import annotations

import hashlib
import platform as _platform
import subprocess
import sys
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import TypedDict


class EnvFingerprint(TypedDict):
    harness_git_sha: str
    models_yaml_sha: str
    mcp_server_version: str
    python_version: str
    platform: str


_REPO_ROOT = Path(__file__).resolve().parents[4]
_MODELS_YAML = Path(__file__).resolve().parents[1] / "data" / "models.yaml"


@lru_cache(maxsize=1)
def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return "unknown"
    if out.returncode != 0:
        return "unknown"
    return out.stdout.strip() or "unknown"


@lru_cache(maxsize=1)
def _models_yaml_sha() -> str:
    if not _MODELS_YAML.exists():
        return "unknown"
    return hashlib.sha256(_MODELS_YAML.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def _mcp_server_version() -> str:
    for dist in ("mcp_server", "mcp-server"):
        try:
            return metadata.version(dist)
        except metadata.PackageNotFoundError:
            continue
    return "unknown"


def fingerprint() -> EnvFingerprint:
    return EnvFingerprint(
        harness_git_sha=_git_sha(),
        models_yaml_sha=_models_yaml_sha(),
        mcp_server_version=_mcp_server_version(),
        python_version=sys.version.split()[0],
        platform=f"{_platform.system().lower()}-{_platform.release()}",
    )


__all__ = ["EnvFingerprint", "fingerprint"]
