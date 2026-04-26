"""Smoke test for the AssetStore Protocol.

Verifies the Protocol shape itself; concrete-store contract tests live in
each store's own test file (test_workspaces.py, test_prompts.py, etc).
"""

from observe.assets import AssetStore
from observe.workspaces import WorkspaceStore


def test_workspace_store_satisfies_protocol():
    s: AssetStore = WorkspaceStore()
    for name in ("list", "get", "put", "delete", "exists"):
        assert callable(getattr(s, name))
