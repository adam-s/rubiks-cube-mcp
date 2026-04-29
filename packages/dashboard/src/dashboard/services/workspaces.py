"""Workspace service.

Wraps `observe.workspaces.WorkspaceStore`. The `delete()` flow needs to
cancel any active runs first; that orchestration lives here so the
route stays a thin adapter.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from observe.workspaces import Workspace, WorkspaceStore


class WorkspaceNotFound(Exception):
    pass


class WorkspaceAlreadyExists(Exception):
    """Raised when `create()` is called with an id that already exists.

    The store's `put()` is intentionally idempotent (merge on existing).
    `create()` is the user-facing "make a NEW workspace" intent, so it
    must refuse a duplicate id rather than silently merging — otherwise
    the New-workspace dialog closes "successfully" and the user thinks
    they created a fresh workspace when they actually got the existing
    one re-selected. Use `WorkspaceService.update()` to mutate fields.
    """

    pass


class WorkspaceService:
    def __init__(self, store: WorkspaceStore | None = None) -> None:
        self.store = store or WorkspaceStore()

    def list(self) -> list[Workspace]:
        return self.store.list()

    def get(self, workspace: str) -> Workspace:
        try:
            return self.store.get(workspace)
        except FileNotFoundError as e:
            raise WorkspaceNotFound(str(e)) from e

    def create(
        self,
        *,
        id: str,
        name: str | None = None,
        description: str = "",
        default_provider: str | None = None,
        default_model: str | None = None,
        default_tool_set: str | None = None,
        tags: list[str] | None = None,
    ) -> Workspace:
        if self.store.exists(id):
            raise WorkspaceAlreadyExists(id)
        return self.store.put(
            Workspace(
                id=id,
                name=name or id,
                description=description,
                default_provider=default_provider,
                default_model=default_model,
                default_tool_set=default_tool_set,
                tags=list(tags or []),
            )
        )

    def update(self, workspace: str, *, fields: dict[str, Any]) -> Workspace:
        """Field-merge onto the stored doc. `fields` is the
        client-provided partial; absent fields keep their stored value.
        """
        existing = self.get(workspace)
        merged = Workspace(
            id=existing.id,
            name=fields.get("name", existing.name)
            if fields.get("name") is not None
            else existing.name,
            description=fields.get("description", existing.description)
            if fields.get("description") is not None
            else existing.description,
            default_provider=fields["default_provider"]
            if "default_provider" in fields
            else existing.default_provider,
            default_model=fields["default_model"]
            if "default_model" in fields
            else existing.default_model,
            default_tool_set=fields["default_tool_set"]
            if "default_tool_set" in fields
            else existing.default_tool_set,
            tags=list(fields["tags"]) if fields.get("tags") is not None else list(existing.tags),
            created_ns=existing.created_ns,
        )
        return self.store.put(merged)

    def exists(self, workspace: str) -> bool:
        return self.store.exists(workspace)

    @staticmethod
    def to_dict(ws: Workspace) -> dict[str, Any]:
        return asdict(ws)


__all__ = ["WorkspaceNotFound", "WorkspaceService"]
