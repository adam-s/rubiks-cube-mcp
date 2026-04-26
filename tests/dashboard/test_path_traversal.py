"""Path traversal in URL params must 400, not 200 or 500."""

from __future__ import annotations

from dashboard.app import app
from fastapi.testclient import TestClient


def test_workspace_dotdot_400(isolated_data_dir):
    """Slug ../ rejected (after URL decode reaches the handler as a single segment)."""
    c = TestClient(app)
    # %2E%2E%2Eetc decodes to '...etc' which contains '..' — not stripped by routing.
    r = c.get("/api/workspaces/%2E%2E.etc/sessions")
    assert r.status_code == 400, r.text


def test_session_bad_slug_400(isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/ok/sessions/%2E%2E.escape/runs")
    assert r.status_code == 400, r.text


def test_run_bad_slug_400(isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/ok/sessions/ok/runs/%2E%2E.boom")
    assert r.status_code == 400, r.text


def test_session_dot_prefix_400(isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/.hidden/sessions")
    assert r.status_code == 400, r.text
