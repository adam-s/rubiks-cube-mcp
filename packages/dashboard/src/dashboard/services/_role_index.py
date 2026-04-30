"""Derive prompt roles (coach / target) from workspace references.

A prompt has no intrinsic role on disk — its role is inferred from
references made to it elsewhere in the workspace:

- `coach`  → linked from any agent with `kind == "orchestrator"`.
- `target` → linked from any agent with `kind != "orchestrator"`,
             OR referenced as `target_prompt_id` by any loop.

Both can be true. The shared `RoleIndex` wraps the join logic so
`CoachPromptView` and `TargetPromptView` can reuse it without
duplicating the read-and-compute path.

The join is workspace-scoped and small in practice (O(10) agents,
O(100) loops at most), so a per-request build is cheap and stays
correct as agents/loops change. No caching.
"""

from __future__ import annotations

from dataclasses import dataclass

from observe.agents import AgentStore
from observe.evolution import EvolutionStore


@dataclass(frozen=True)
class RoleIndex:
    """Set of prompt ids that fall into each role bucket."""

    coach_ids: frozenset[str]
    target_ids: frozenset[str]

    def roles_for(self, prompt_id: str) -> list[str]:
        """Stable order: coach first, target second. Both possible."""
        out: list[str] = []
        if prompt_id in self.coach_ids:
            out.append("coach")
        if prompt_id in self.target_ids:
            out.append("target")
        return out


def build_role_index(workspace: str) -> RoleIndex:
    """Scan agents + loops once, return a RoleIndex keyed by prompt id.

    Read failures (e.g. an agents directory permission glitch) degrade
    gracefully — the route returning the prompt list still succeeds,
    just without the affected references contributing role hints.
    Better to show a list-without-badges than to 500 the whole view.
    """
    coach_ids: set[str] = set()
    target_ids: set[str] = set()
    try:
        for a in AgentStore().list(workspace=workspace):
            pid = a.prompt_id
            if not pid:
                continue
            if a.kind == "orchestrator":
                coach_ids.add(pid)
            else:
                target_ids.add(pid)
    except Exception:  # noqa: BLE001
        pass
    try:
        for loop in EvolutionStore().list(workspace=workspace):
            target_ids.add(loop.target_prompt_id)
    except Exception:  # noqa: BLE001
        pass
    return RoleIndex(
        coach_ids=frozenset(coach_ids),
        target_ids=frozenset(target_ids),
    )


__all__ = ["RoleIndex", "build_role_index"]
