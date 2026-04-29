"""Saved agent bundles: (provider, model, tool_set, prompt) reusable definitions."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from observe._io import atomic_write_json, from_doc, new_id
from observe.locks import workspace_write_lock
from observe.paths import workspace_dir


def agents_dir(workspace: str) -> Path:
    p = workspace_dir(workspace) / "agents"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    provider: str
    model: str | None = None
    tool_set: str | None = None
    prompt_id: str | None = None
    default_config: dict[str, Any] = field(default_factory=dict)
    kind: str = "solver"
    created_ns: int = 0
    updated_ns: int = 0


def _path(workspace: str, agent_id: str) -> Path:
    return agents_dir(workspace) / f"{agent_id}.json"


class AgentStore:
    """AssetStore for saved agent bundles.

    `put(agent, workspace=...)` creates a new agent if `agent.id` is empty;
    otherwise updates the existing one (preserving created_ns, refreshing
    updated_ns). Field validation: `tool_set` must be a string registry
    name.
    """

    def list(self, *, workspace: str | None = None) -> list[Agent]:
        assert workspace is not None, "workspace required"
        out: list[Agent] = []
        for f in agents_dir(workspace).glob("*.json"):
            try:
                out.append(from_doc(Agent, json.loads(f.read_text("utf-8"))))
            except (json.JSONDecodeError, TypeError):
                continue
        out.sort(key=lambda a: a.updated_ns, reverse=True)
        return out

    def get(self, asset_id: str, *, workspace: str | None = None) -> Agent:
        assert workspace is not None, "workspace required"
        p = _path(workspace, asset_id)
        if not p.exists():
            raise FileNotFoundError(f"agent not found: {workspace}/{asset_id}")
        return from_doc(Agent, json.loads(p.read_text("utf-8")))

    def put(self, asset: Agent, *, workspace: str | None = None) -> Agent:
        assert workspace is not None, "workspace required"
        if asset.tool_set is not None and not isinstance(asset.tool_set, str):
            raise TypeError("tool_set must be a string registry name (e.g. 'cube')")
        now = time.time_ns()
        # Workspace-wide lock: agent updates do read-merge-rewrite, so without
        # the lock two concurrent PATCHes that touch disjoint fields can lose
        # one of them (last writer's `merged` overwrites). The route at
        # api_update_agent already does the merge inside this method, so the
        # lock alone is enough — no separate ETag needed for agents.
        with workspace_write_lock(workspace):
            if not asset.id:
                aid = new_id()
                agent = Agent(
                    id=aid,
                    name=asset.name,
                    provider=asset.provider,
                    model=asset.model,
                    tool_set=asset.tool_set,
                    prompt_id=asset.prompt_id,
                    default_config=dict(asset.default_config),
                    kind=asset.kind,
                    created_ns=now,
                    updated_ns=now,
                )
                atomic_write_json(_path(workspace, aid), asdict(agent))
                return agent

            p = _path(workspace, asset.id)
            if not p.exists():
                raise FileNotFoundError(f"agent not found: {workspace}/{asset.id}")
            cur = from_doc(Agent, json.loads(p.read_text("utf-8")))
            merged = Agent(
                id=cur.id,
                name=asset.name,
                provider=cur.provider,  # provider is immutable post-create
                model=asset.model,
                tool_set=asset.tool_set,
                prompt_id=asset.prompt_id,
                default_config=dict(asset.default_config),
                kind=asset.kind,
                created_ns=cur.created_ns,
                updated_ns=now,
            )
            atomic_write_json(p, asdict(merged))
            return merged

    def patch(
        self,
        asset_id: str,
        partial: dict[str, Any],
        *,
        workspace: str | None = None,
    ) -> Agent:
        """PATCH semantics: read-merge-write under the lock.

        `partial` is a dict of fields to update. Keys not present are left at
        their current stored value. Two concurrent patches with disjoint keys
        both land. `provider` is rejected (immutable post-create); `id` and
        `created_ns` are silently ignored.
        """
        assert workspace is not None, "workspace required"
        if "provider" in partial:
            raise ValueError("agent.provider is immutable post-create")
        if (
            "tool_set" in partial
            and partial["tool_set"] is not None
            and not isinstance(partial["tool_set"], str)
        ):
            raise TypeError("tool_set must be a string registry name (e.g. 'cube')")
        with workspace_write_lock(workspace):
            p = _path(workspace, asset_id)
            if not p.exists():
                raise FileNotFoundError(f"agent not found: {workspace}/{asset_id}")
            cur = from_doc(Agent, json.loads(p.read_text("utf-8")))
            merged = Agent(
                id=cur.id,
                name=partial.get("name", cur.name),
                provider=cur.provider,
                model=partial["model"] if "model" in partial else cur.model,
                tool_set=partial["tool_set"] if "tool_set" in partial else cur.tool_set,
                prompt_id=partial["prompt_id"] if "prompt_id" in partial else cur.prompt_id,
                default_config=(
                    dict(partial["default_config"])
                    if "default_config" in partial and partial["default_config"] is not None
                    else dict(cur.default_config)
                ),
                kind=partial.get("kind", cur.kind),
                created_ns=cur.created_ns,
                updated_ns=time.time_ns(),
            )
            atomic_write_json(p, asdict(merged))
            return merged

    def delete(self, asset_id: str, *, workspace: str | None = None) -> None:
        assert workspace is not None, "workspace required"
        with workspace_write_lock(workspace):
            p = _path(workspace, asset_id)
            if p.exists():
                p.unlink()

    def exists(self, asset_id: str, *, workspace: str | None = None) -> bool:
        assert workspace is not None, "workspace required"
        return _path(workspace, asset_id).exists()


__all__ = [
    "Agent",
    "AgentStore",
    "agents_dir",
]
