"""Coach-prompt view service.

Presentation-layer wrapper that filters the workspace's prompts down
to "coach" — i.e. prompts referenced by any orchestrator agent — and
attaches the divergent stats column for that kind: how many
orchestrator agents are currently linked.

Storage stays unchanged: a coach prompt IS a regular Prompt; it only
becomes "coach" by virtue of an orchestrator agent linking to it via
`agent.prompt_id`. This view computes that role on the fly so a
prompt can shift in/out of the coach bucket without any state change
to the prompt itself.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from dashboard.services.orchestrator import DEFAULT_COACH_PROMPT_BODY
from dashboard.services.prompts import PromptService

from ._role_index import build_role_index


class CoachPromptView:
    """Read-side view: coach prompts + linked-agent counts.

    Mint operations (creating a new coach prompt seeded with the
    default body) live here too so the frontend's "+ new coach prompt"
    button has one verb to call.
    """

    def __init__(self, prompts: PromptService | None = None) -> None:
        self.prompts = prompts or PromptService()

    @staticmethod
    def default_body() -> str:
        """The starter template for new coach prompts.

        Mirrored from `_make_real_orchestrator_callable`'s fallback —
        when an orchestrator agent has no linked prompt, this is the
        text the LLM sees as `system=`. New coach prompts seeded
        with it inherit "what the orchestrator does today" as their
        v1 body, so the user can edit FROM that baseline rather
        than from a blank canvas.
        """
        return DEFAULT_COACH_PROMPT_BODY

    def list(self, workspace: str) -> list[dict[str, Any]]:
        """List coach prompts with `linked_agent_count` per row.

        Stats column for the coach kind is "linked from N orchestrator
        agents" — that's what tells the user whether a coach prompt is
        actually in use. Versionsless / runless stats (n_runs, solve%,
        cost) are deliberately NOT computed for coach prompts; they
        don't directly drive runs.
        """
        from observe.agents import AgentStore

        index = build_role_index(workspace)
        rows = self.prompts.list(workspace)

        # Count orchestrator-agent references per prompt id. Repeats
        # are possible (multiple orchestrator agents linking to the
        # same coach prompt — the 1-to-many we're explicitly designing
        # for); count them all.
        linkage = Counter[str]()
        try:
            for a in AgentStore().list(workspace=workspace):
                if a.kind == "orchestrator" and a.prompt_id:
                    linkage[a.prompt_id] += 1
        except Exception:  # noqa: BLE001
            pass

        coach_rows: list[dict[str, Any]] = []
        for row in rows:
            pid = row.get("id")
            if pid not in index.coach_ids:
                continue
            coach_rows.append({
                **row,
                "kind": "coach",
                "linked_agent_count": int(linkage.get(pid, 0)),
            })
        return coach_rows

    def mint(self, workspace: str, *, name: str, body: str | None = None) -> dict[str, Any]:
        """Create a new prompt with the coach kind's defaults.

        Body defaults to `default_body()` so the user gets a working
        starter. Returns the saved prompt as a dict (PromptService.to_dict
        shape) so the caller can navigate to it immediately.
        """
        if not name or not name.strip():
            raise ValueError("coach prompt requires a non-empty name")
        text = body if body is not None else DEFAULT_COACH_PROMPT_BODY
        prompt = self.prompts.save(
            workspace,
            prompt_id=None,
            name=name.strip(),
            body=text,
        )
        return PromptService.to_dict(prompt)


__all__ = ["CoachPromptView"]
