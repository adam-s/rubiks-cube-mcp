"""Target-prompt view service.

Presentation-layer wrapper that filters the workspace's prompts down
to "target" — i.e. prompts that drive solver runs — and attaches the
divergent stats column for that kind: per-prompt run aggregates
(n_runs, n_solved, total_cost_usd).

Storage stays unchanged: a target prompt IS a regular Prompt; it
becomes "target" by virtue of being linked from a solver agent OR
appearing as `target_prompt_id` of any loop. Both signals are
computed by `RoleIndex`.

Run aggregates here mirror the per-prompt rollup the frontend does
client-side today via `web/src/lib/derive/promptStats.ts` — this
view returns the same numbers from the server so the typed list
shape carries everything the row needs without a second fetch.
"""

from __future__ import annotations

from typing import Any

from dashboard.services.prompts import PromptService

from ._role_index import build_role_index


class TargetPromptView:
    """Read-side view: target prompts + run-stat aggregates."""

    def __init__(self, prompts: PromptService | None = None) -> None:
        self.prompts = prompts or PromptService()

    def list(self, workspace: str, *, runs_window: int = 200) -> list[dict[str, Any]]:
        """List target prompts with run aggregates per row.

        `runs_window` caps how many recent runs to scan when computing
        aggregates. The default of 200 matches the window the prompts
        view's right pane already pulls, so per-prompt stats lined up
        in the list match per-prompt stats shown when that prompt is
        focused. Bump if the workspace has thousands of recent runs
        and you need historical totals.
        """
        from observe import run_index

        # "target" rule: any prompt that is NOT specifically a coach
        # prompt. Orphan prompts (no agent links + no loop targeting)
        # default to target — they're the dominant case in fresh
        # workspaces and a "+ new target" button must produce a row
        # the user can immediately see and click. Coach is the special
        # case (must be explicitly linked from an orchestrator agent).
        index = build_role_index(workspace)
        rows = self.prompts.list(workspace)

        # Aggregate by prompt id. We could also break this out per-
        # version (matching the frontend's `versionStats`) but the
        # row-level rollup is what the LIST cell needs; per-version
        # stats can be computed when the user drills into VersionList.
        agg: dict[str, dict[str, float | int]] = {}
        try:
            for entry in run_index.recent(workspace, limit=runs_window):
                meta = entry.get("meta") or {}
                pid = meta.get("prompt_id")
                if not isinstance(pid, str) or not pid:
                    continue
                bucket = agg.setdefault(
                    pid, {"n_runs": 0, "n_solved": 0, "total_cost_usd": 0.0}
                )
                bucket["n_runs"] = int(bucket["n_runs"]) + 1
                if entry.get("status") == "solved":
                    bucket["n_solved"] = int(bucket["n_solved"]) + 1
                cost = meta.get("cost_usd")
                if isinstance(cost, (int, float)) and cost > 0:
                    bucket["total_cost_usd"] = float(bucket["total_cost_usd"]) + float(cost)
        except Exception:  # noqa: BLE001
            # An index read failure shouldn't sink the whole list.
            pass

        target_rows: list[dict[str, Any]] = []
        for row in rows:
            pid = row.get("id")
            # Include if positively a target (linked-from-solver or
            # loop-target) OR if orphan (not specifically a coach).
            # A prompt that's coach-only is excluded.
            if pid in index.coach_ids and pid not in index.target_ids:
                continue
            stats = agg.get(pid, {"n_runs": 0, "n_solved": 0, "total_cost_usd": 0.0})
            target_rows.append({
                **row,
                "kind": "target",
                "n_runs": int(stats["n_runs"]),
                "n_solved": int(stats["n_solved"]),
                "total_cost_usd": float(stats["total_cost_usd"]),
            })
        return target_rows

    def mint(self, workspace: str, *, name: str, body: str | None = None) -> dict[str, Any]:
        """Create a new target prompt.

        Unlike coach prompts, there is no default body — target prompts
        are domain-specific (solve a Rubik's cube, summarize a doc,
        whatever). Empty body is allowed (the user fills it in via the
        editor immediately after).
        """
        if not name or not name.strip():
            raise ValueError("target prompt requires a non-empty name")
        text = body if body is not None else ""
        prompt = self.prompts.save(
            workspace,
            prompt_id=None,
            name=name.strip(),
            body=text,
        )
        return PromptService.to_dict(prompt)


__all__ = ["TargetPromptView"]
