"""AssetStore Protocol — common shape for on-disk asset buckets.

Concrete stores live alongside this module (workspaces, prompts, agents, ...).
Each store backs a directory under `<data_root>/workspaces/<id>/` (or the
data root itself, for global stores like WorkspaceStore).

Symmetry with `web/src/lib/assets/` is intentional: the same five method
names exist on both sides.
"""

from __future__ import annotations

from typing import Protocol, TypeVar

T = TypeVar("T")


class AssetStore(Protocol[T]):
    def list(self, *, workspace: str | None = None) -> list[T]: ...

    def get(self, asset_id: str, *, workspace: str | None = None) -> T: ...

    def put(self, asset: T, *, workspace: str | None = None) -> T: ...

    def delete(self, asset_id: str, *, workspace: str | None = None) -> None: ...

    def exists(self, asset_id: str, *, workspace: str | None = None) -> bool: ...


__all__ = ["AssetStore"]
