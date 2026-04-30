"""Player-piano UI command channel: POST /api/ui/command publishes to /ws/ui."""

from __future__ import annotations

from dashboard.app import app
from fastapi.testclient import TestClient


def _connect_ui(client: TestClient):
    """Open a /ws/ui subscription. The channel has no resume protocol;
    fresh subscribers see no preamble — they pick up the next publish.
    """
    return client.websocket_connect("/ws/ui")


def test_post_navigate_publishes_to_ui_ws(monkeypatch, isolated_data_dir):
    """Round-trip: POST {type: "navigate", payload: {...}} → the open
    /ws/ui subscriber receives the same shape stamped with `ts_ns`.
    Response carries `delivered_to: 1` — the closed-loop signal.
    """
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={
                    "type": "navigate",
                    "payload": {
                        "workspace": "default",
                        "session_id": "1700000000-sess",
                        "run_id": "1700000000-run",
                    },
                },
            )
            assert r.status_code == 200, r.text
            assert r.json() == {
                "ok": True,
                "type": "navigate",
                "delivered_to": 1,
            }

            msg = ws.receive_json()
            assert msg["type"] == "navigate"
            assert msg["payload"] == {
                "workspace": "default",
                "session_id": "1700000000-sess",
                "run_id": "1700000000-run",
            }
            # Server stamps ts_ns so the frontend can ignore stale commands
            # if it ever needs to dedupe.
            assert isinstance(msg["ts_ns"], int)


def test_post_set_view_round_trip(monkeypatch, isolated_data_dir):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "set_view", "payload": {"mode": "prompts"}},
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["type"] == "set_view"
            assert msg["payload"] == {"mode": "prompts"}


def test_post_set_view_accepts_docs_mode(monkeypatch, isolated_data_dir):
    """Regression: the docs view was added but `UISetViewPayload` was
    only updated for `timeline` / `prompts`, so `mcp_control` and
    `/api/ui/command` rejected `mode="docs"` with a 422. The frontend
    has rendered docs view since the docs landed, but the player-piano
    couldn't drive to it. Three layers had to agree on the allow-list
    (frontend type, backend schema, mcp_control validator); this guards
    the backend layer.
    """
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "set_view", "payload": {"mode": "docs"}},
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["type"] == "set_view"
            assert msg["payload"] == {"mode": "docs"}


def test_post_set_view_rejects_unknown_mode(monkeypatch, isolated_data_dir):
    """Pair to the docs-mode test: only the explicit allow-list is
    accepted; anything else is a 422. Without this, dropping a typo
    into the payload would silently set `viewMode` to garbage in the
    browser and the dashboard would render no view at all."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        r = c.post(
            "/api/ui/command",
            json={"type": "set_view", "payload": {"mode": "garbage"}},
        )
        # Dashboard maps Pydantic validation to 400 (not the FastAPI
        # default 422) — the route uses HTTPException(400, str(e)).
        assert r.status_code == 400, r.text
        assert "timeline" in r.text and "prompts" in r.text and "docs" in r.text


def test_post_set_compare_round_trip(monkeypatch, isolated_data_dir):
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={
                    "type": "set_compare",
                    "payload": {
                        "workspace": "default",
                        "prompt_id": "p1",
                        "version_a": "v1",
                        "version_b": "v2",
                    },
                },
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["type"] == "set_compare"
            assert msg["payload"]["version_a"] == "v1"
            assert msg["payload"]["version_b"] == "v2"


def test_post_set_active_prompt_round_trip(monkeypatch, isolated_data_dir):
    """Prompt verb: focus a prompt/version without abusing run navigation."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={
                    "type": "set_active_prompt",
                    "payload": {
                        "workspace": "default",
                        "prompt_id": "p1",
                        "version_id": "v1",
                    },
                },
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["type"] == "set_active_prompt"
            assert msg["payload"] == {
                "workspace": "default",
                "prompt_id": "p1",
                "version_id": "v1",
            }


def test_post_scrub_to_round_trip(monkeypatch, isolated_data_dir):
    """Narration verb: scrub_to(t) drives the dashboard playhead."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "scrub_to", "payload": {"t": 1234567890}},
            )
            assert r.status_code == 200, r.text
            assert r.json()["delivered_to"] == 1
            msg = ws.receive_json()
            assert msg["type"] == "scrub_to"
            assert msg["payload"] == {"t": 1234567890}


def test_post_focus_event_round_trip(monkeypatch, isolated_data_dir):
    """Narration verb: focus_event lights the trace row + Inspector."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "focus_event", "payload": {"event_id": "evt-7"}},
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["type"] == "focus_event"
            assert msg["payload"]["event_id"] == "evt-7"


def test_post_set_playing_round_trip(monkeypatch, isolated_data_dir):
    """Narration verb: set_playing toggles the timestrip RAF."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "set_playing", "payload": {"playing": True}},
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["type"] == "set_playing"
            assert msg["payload"] == {"playing": True}


def test_post_set_sidebar_tab_round_trip(monkeypatch, isolated_data_dir):
    """Tab verb: drives `ui.sidebarTab` (was local component state pre-Slice 4)."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "set_sidebar_tab", "payload": {"tab": "library"}},
            )
            assert r.status_code == 200, r.text
            assert r.json()["delivered_to"] == 1
            msg = ws.receive_json()
            assert msg["type"] == "set_sidebar_tab"
            assert msg["payload"] == {"tab": "library"}


def test_post_set_vd_tab_round_trip(monkeypatch, isolated_data_dir):
    """Tab verb: drives `ui.vdTab`."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            r = c.post(
                "/api/ui/command",
                json={"type": "set_vd_tab", "payload": {"tab": "runs"}},
            )
            assert r.status_code == 200, r.text
            msg = ws.receive_json()
            assert msg["payload"] == {"tab": "runs"}


def test_post_open_close_dialog_round_trip(monkeypatch, isolated_data_dir):
    """Dialog verbs: open/close pair drives the named ui flag."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws:
            c.post(
                "/api/ui/command",
                json={"type": "open_dialog", "payload": {"dialog": "wizard"}},
            )
            msg = ws.receive_json()
            assert msg["type"] == "open_dialog"
            assert msg["payload"] == {"dialog": "wizard"}

            c.post(
                "/api/ui/command",
                json={"type": "close_dialog", "payload": {"dialog": "wizard"}},
            )
            msg = ws.receive_json()
            assert msg["type"] == "close_dialog"


def test_invalid_tab_value_rejected(monkeypatch, isolated_data_dir):
    """Schema discipline: tab payloads use Literal — bad values 4xx."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        r = c.post(
            "/api/ui/command",
            json={"type": "set_sidebar_tab", "payload": {"tab": "nonsense"}},
        )
        assert 400 <= r.status_code < 500, r.text
        r = c.post(
            "/api/ui/command",
            json={"type": "open_dialog", "payload": {"dialog": "nonsense"}},
        )
        assert 400 <= r.status_code < 500, r.text


def test_scrub_to_rejects_non_int_t(monkeypatch, isolated_data_dir):
    """Schema discipline: `t` is `int` (ns). A string-shaped value is
    a wire bug, not a valid scrub — the route should refuse before
    publishing."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        r = c.post(
            "/api/ui/command",
            json={"type": "scrub_to", "payload": {"t": "not-a-number"}},
        )
        assert 400 <= r.status_code < 500, r.text


def test_unknown_command_type_rejected(monkeypatch, isolated_data_dir):
    """The discriminated union refuses unknown `type` values at parse
    time — no need for the route to hand-roll validation. FastAPI
    returns 4xx (400 for tagged-union-tag mismatch) with the
    pydantic detail attached.
    """
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        r = c.post(
            "/api/ui/command",
            json={"type": "definitely-not-a-command", "payload": {}},
        )
        assert 400 <= r.status_code < 500, r.text
        assert "definitely-not-a-command" in r.text


def test_command_endpoint_403s_without_launch_gate(isolated_data_dir, monkeypatch):
    """Driving the UI from outside is the same trust level as launching
    runs. Without the gate, the endpoint refuses.
    """
    monkeypatch.delenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", raising=False)
    with TestClient(app) as c:
        r = c.post(
            "/api/ui/command",
            json={"type": "set_view", "payload": {"mode": "prompts"}},
        )
        assert r.status_code == 403, r.text


def test_publish_with_no_subscribers_signals_zero_delivered(
    monkeypatch, isolated_data_dir
):
    """No open /ws/ui clients → publish doesn't crash, route still
    returns 200, but `delivered_to == 0`. This is the closed-loop
    signal an LLM-side caller branches on ("nobody's listening — tell
    the user to refresh") instead of silently looking like success.
    """
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        r = c.post(
            "/api/ui/command",
            json={"type": "set_workspace", "payload": {"workspace": "default"}},
        )
        assert r.status_code == 200, r.text
        assert r.json() == {
            "ok": True,
            "type": "set_workspace",
            "delivered_to": 0,
        }


def test_two_subscribers_both_receive(monkeypatch, isolated_data_dir):
    """Player-piano fan-out: every open dashboard tab follows the LLM,
    and `delivered_to` reflects the live count."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        with _connect_ui(c) as ws_a, _connect_ui(c) as ws_b:
            r = c.post(
                "/api/ui/command",
                json={"type": "set_view", "payload": {"mode": "timeline"}},
            )
            assert r.status_code == 200, r.text
            assert r.json()["delivered_to"] == 2
            for ws in (ws_a, ws_b):
                msg = ws.receive_json()
                assert msg["type"] == "set_view"
                assert msg["payload"]["mode"] == "timeline"


def test_get_ui_state_initial_no_publishes(isolated_data_dir):
    """Read-back endpoint with no publishes yet: `last_command` is null,
    `subscriber_count` reflects current /ws/ui subscriptions. Read is
    not gated — closed-loop verification has to work without the
    write gate, otherwise an LLM that hits a 403 on POST has no way
    to diagnose what went wrong."""
    with TestClient(app) as c:
        r = c.get("/api/ui/state")
        assert r.status_code == 200, r.text
        body = r.json()
        # Hub state persists across tests (module-level singleton); we
        # only assert the shape is correct, not that last_command is
        # null. subscriber_count is process-state, just must be int.
        assert "last_command" in body
        assert isinstance(body["subscriber_count"], int)


def test_get_ui_state_after_publish_returns_last_frame(
    monkeypatch, isolated_data_dir
):
    """After a publish, the next GET /api/ui/state returns the same
    frame — the LLM can verify what the dashboard most recently
    received without re-reading every individual UI store field."""
    monkeypatch.setenv("RUBIKS_DASHBOARD_ALLOW_LAUNCH", "1")
    with TestClient(app) as c:
        # Publish a distinctive command.
        r = c.post(
            "/api/ui/command",
            json={
                "type": "navigate",
                "payload": {
                    "workspace": "default",
                    "session_id": "verify-sess",
                    "run_id": "verify-run",
                },
            },
        )
        assert r.status_code == 200, r.text

        # Read it back.
        r2 = c.get("/api/ui/state")
        assert r2.status_code == 200, r2.text
        body = r2.json()
        assert body["last_command"]["type"] == "navigate"
        assert body["last_command"]["payload"]["session_id"] == "verify-sess"
        assert isinstance(body["last_command"]["ts_ns"], int)


def test_get_ui_state_subscriber_count_tracks_connections(
    isolated_data_dir,
):
    """subscriber_count rises when a tab connects and falls when it
    disconnects. The exact baseline depends on what other tests left
    behind (Hub is a module singleton); we assert the *delta* across a
    connect/disconnect."""
    with TestClient(app) as c:
        baseline = c.get("/api/ui/state").json()["subscriber_count"]
        with _connect_ui(c):
            during = c.get("/api/ui/state").json()["subscriber_count"]
            assert during == baseline + 1
        # After disconnect, count returns to baseline. Allow one polling
        # tick — TestClient closes synchronously, so this is reliable.
        after = c.get("/api/ui/state").json()["subscriber_count"]
        assert after == baseline
