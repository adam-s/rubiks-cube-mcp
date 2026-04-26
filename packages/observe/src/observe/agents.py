"""Saved agent bundles: (provider, model, tool_set, prompt) reusable definitions."""

from __future__ import annotations

import json
import secrets
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from observe.paths import workspace_dir


def agents_dir(workspace: str) -> Path:
    p = workspace_dir(workspace) / "agents"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _new_id() -> str:
    return f"{int(time.time())}-{secrets.token_hex(8)}"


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


def list_agents(workspace: str) -> list[Agent]:
    out: list[Agent] = []
    for f in agents_dir(workspace).glob("*.json"):
        try:
            out.append(Agent(**json.loads(f.read_text("utf-8"))))
        except (json.JSONDecodeError, TypeError):
            continue
    out.sort(key=lambda a: a.updated_ns, reverse=True)
    return out


def get_agent(workspace: str, agent_id: str) -> Agent:
    p = _path(workspace, agent_id)
    if not p.exists():
        raise FileNotFoundError(f"agent not found: {workspace}/{agent_id}")
    return Agent(**json.loads(p.read_text("utf-8")))


def save_agent(
    workspace: str,
    *,
    name: str,
    provider: str,
    model: str | None = None,
    tool_set: str | None = None,
    prompt_id: str | None = None,
    default_config: dict[str, Any] | None = None,
    kind: str = "solver",
) -> Agent:
    if tool_set is not None and not isinstance(tool_set, str):
        raise TypeError("tool_set must be a string registry name (e.g. 'cube')")
    aid = _new_id()
    now = time.time_ns()
    agent = Agent(
        id=aid,
        name=name,
        provider=provider,
        model=model,
        tool_set=tool_set,
        prompt_id=prompt_id,
        default_config=dict(default_config or {}),
        kind=kind,
        created_ns=now,
        updated_ns=now,
    )
    _path(workspace, aid).write_text(
        json.dumps(asdict(agent), separators=(",", ":")), encoding="utf-8"
    )
    return agent


def update_agent(
    workspace: str,
    agent_id: str,
    *,
    name: str | None = None,
    model: str | None = None,
    tool_set: str | None = None,
    prompt_id: str | None = None,
    default_config: dict[str, Any] | None = None,
    kind: str | None = None,
) -> Agent:
    if tool_set is not None and not isinstance(tool_set, str):
        raise TypeError("tool_set must be a string registry name (e.g. 'cube')")
    cur = get_agent(workspace, agent_id)
    updated = Agent(
        id=cur.id,
        name=name if name is not None else cur.name,
        provider=cur.provider,
        model=model if model is not None else cur.model,
        tool_set=tool_set if tool_set is not None else cur.tool_set,
        prompt_id=prompt_id if prompt_id is not None else cur.prompt_id,
        default_config=dict(default_config) if default_config is not None else cur.default_config,
        kind=kind if kind is not None else cur.kind,
        created_ns=cur.created_ns,
        updated_ns=time.time_ns(),
    )
    _path(workspace, agent_id).write_text(
        json.dumps(asdict(updated), separators=(",", ":")), encoding="utf-8"
    )
    return updated


__all__ = [
    "Agent",
    "agents_dir",
    "list_agents",
    "get_agent",
    "save_agent",
    "update_agent",
]
