
import observe
from dashboard.app import app
from fastapi.testclient import TestClient


def test_run_summary_endpoint(isolated_data_dir):
    workspace = "demo"
    sid = observe.start_session(workspace=workspace, meta={})
    run = observe.start_run(
        session_id=sid,
        workspace=workspace,
        meta={"model": "gpt-4o-mini", "provider": "openai"},
    )
    rid = run.run_id
    run.log("tool_call", tool="scramble", result_state="U" * 54, latency_ms=1, ok=True)
    run.log(
        "model_response",
        turn=2,
        stop_reason="tool_use",
        in_tokens=20,
        out_tokens=10,
        cost_delta_usd=0.0002,
        tool_call_count=1,
        latency_ms=50,
    )
    run.end(status="solved", final_facelet="Z" * 54, is_solved=True)

    c = TestClient(app)
    r = c.get(f"/api/workspaces/{workspace}/sessions/{sid}/runs/{rid}/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "solved"
    assert body["turns"] == 2
    assert body["tokens_in"] == 20
    assert body["tokens_out"] == 10
    assert abs(body["cost_usd"] - 0.0002) < 1e-9
    assert body["model"] == "gpt-4o-mini"
    assert body["provider"] == "openai"
    assert body["is_solved"] is True


def test_run_summary_missing_returns_404(isolated_data_dir):
    c = TestClient(app)
    r = c.get("/api/workspaces/x/sessions/y/runs/z/summary")
    assert r.status_code == 404
