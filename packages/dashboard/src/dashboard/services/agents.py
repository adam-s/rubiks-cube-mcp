"""Agent service.

Wraps `observe.agents.AgentStore`. PATCH semantics live in
`AgentStore.patch` (read-merge-write under the workspace lock); this
service is the route-side adapter.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from observe.agents import Agent, AgentStore


class AgentNotFound(Exception):
    pass


class AgentValidationError(ValueError):
    pass


class AgentService:
    def __init__(self, store: AgentStore | None = None) -> None:
        self.store = store or AgentStore()

    def list(self, workspace: str) -> list[Agent]:
        return self.store.list(workspace=workspace)

    def get(self, workspace: str, agent_id: str) -> Agent:
        try:
            return self.store.get(agent_id, workspace=workspace)
        except FileNotFoundError as e:
            raise AgentNotFound(str(e)) from e

    def create(
        self,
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
        try:
            return self.store.put(
                Agent(
                    id="",
                    name=name,
                    provider=provider,
                    model=model,
                    tool_set=tool_set,
                    prompt_id=prompt_id,
                    default_config=dict(default_config or {}),
                    kind=kind,
                ),
                workspace=workspace,
            )
        except TypeError as e:
            raise AgentValidationError(str(e)) from e

    def patch(
        self, workspace: str, agent_id: str, partial: dict[str, Any]
    ) -> Agent:
        try:
            return self.store.patch(agent_id, partial, workspace=workspace)
        except FileNotFoundError as e:
            raise AgentNotFound(str(e)) from e
        except (TypeError, ValueError) as e:
            raise AgentValidationError(str(e)) from e

    def delete(self, workspace: str, agent_id: str) -> None:
        if not self.store.exists(agent_id, workspace=workspace):
            raise AgentNotFound(f"agent not found: {agent_id}")
        self.store.delete(agent_id, workspace=workspace)

    @staticmethod
    def to_dict(agent: Agent) -> dict[str, Any]:
        return asdict(agent)


__all__ = ["AgentNotFound", "AgentService", "AgentValidationError"]
