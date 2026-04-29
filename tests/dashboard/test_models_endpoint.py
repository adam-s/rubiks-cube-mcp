from dashboard.app import app
from fastapi.testclient import TestClient


def test_get_models_returns_five_with_capabilities():
    c = TestClient(app)
    r = c.get("/api/models")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list)
    assert len(body) == 5
    ids = [m["id"] for m in body]
    assert ids == [
        "gpt-4o-mini",
        "gpt-5",
        "claude-haiku-4-5",
        "claude-opus-4-7",
        "fake",
    ]
    for m in body:
        assert "capabilities" in m and isinstance(m["capabilities"], dict)
        assert set(m["capabilities"]) == {
            "text",
            "thinking",
            "streaming",
            "parallel_tools",
            "structured_output",
            "cache_input",
        }
        assert "pricing" in m and "input_per_million_usd" in m["pricing"]
