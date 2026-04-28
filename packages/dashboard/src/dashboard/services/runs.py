"""Run service.

Wraps the read+lifecycle paths for runs. `launch()` and the registry
itself stay in `dashboard.control` since they own the asyncio task tree;
this service is the route-side adapter for read endpoints + delete.
"""

from __future__ import annotations

from typing import Any

import observe
from observe import run_index


class RunNotFound(Exception):
    pass


class RunActiveError(Exception):
    """Raised when delete is attempted on a run still tracked by the
    registry. The route surfaces 409.
    """


class RunService:
    def list(self, workspace: str, session_id: str) -> list[dict[str, Any]]:
        return observe.list_runs(workspace, session_id)

    def get(
        self, workspace: str, session_id: str, run_id: str
    ) -> list[dict[str, Any]]:
        try:
            return observe.read_events(workspace, session_id, run_id)
        except FileNotFoundError as e:
            raise RunNotFound(str(e)) from e

    def summary(
        self, workspace: str, session_id: str, run_id: str
    ) -> dict[str, Any]:
        try:
            return observe.summarize_run(workspace, session_id, run_id)
        except FileNotFoundError as e:
            raise RunNotFound(str(e)) from e

    def recent(self, workspace: str, limit: int = 50) -> list[dict[str, Any]]:
        # Self-heals from missing/dirty index. See run_index.reconcile_on_startup.
        run_index.reconcile_on_startup(workspace)
        return run_index.recent(workspace, limit=limit)

    def delete(
        self,
        workspace: str,
        session_id: str,
        run_id: str,
        *,
        is_active: bool,
    ) -> None:
        """Unlinks the JSONL, the notes sidecar, and the summary sidecar,
        and drops the keyed run-index entry. Refuses if the run is still
        active (caller passes `is_active = registry.get(run_id) is not None`).
        """
        p = observe.run_path(workspace, session_id, run_id)
        if not p.exists():
            raise RunNotFound(f"run not found: {run_id}")
        if is_active:
            raise RunActiveError(
                f"run is active; cancel before deleting: {run_id}"
            )
        p.unlink()
        from observe.notes import notes_path

        n = notes_path(p)
        if n.exists():
            n.unlink()
        sidecar = observe.summary_sidecar_path(p)
        if sidecar.exists():
            sidecar.unlink()
        run_index.remove(workspace, run_id)


__all__ = ["RunActiveError", "RunNotFound", "RunService"]
