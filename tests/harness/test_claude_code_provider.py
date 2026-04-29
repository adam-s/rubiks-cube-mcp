"""Unit tests for the Claude Code (`claude --print`) driver.

We never shell out to the real `claude` binary in tests. We stub
`asyncio.create_subprocess_exec` and pre-populate the run JSONL the harness
would have minted before spawning the subprocess.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from harness import claude_code
from harness.runner import RunConfig

pytestmark = pytest.mark.anyio


_SOLVED = "U" * 9 + "R" * 9 + "F" * 9 + "D" * 9 + "L" * 9 + "B" * 9


class _FakeReader:
    """Minimal StreamReader stand-in: supports readline() and read()."""

    def __init__(self, payload: bytes = b"", lines: list[bytes] | None = None):
        if lines is not None:
            self._lines = [ln if ln.endswith(b"\n") else ln + b"\n" for ln in lines]
            self._tail = b""
        else:
            self._lines = []
            self._tail = payload

    async def readline(self) -> bytes:
        if self._lines:
            return self._lines.pop(0)
        if self._tail:
            data, self._tail = self._tail, b""
            return data
        return b""

    async def read(self, n: int = -1) -> bytes:
        data = b"".join(self._lines) + self._tail
        self._lines = []
        self._tail = b""
        return data


class _FakeProc:
    def __init__(
        self,
        returncode: int = 0,
        stdout_lines: list[bytes] | None = None,
        stderr: bytes = b"",
    ):
        self.returncode = returncode
        self.stdout = _FakeReader(lines=stdout_lines or [])
        self.stderr = _FakeReader(payload=stderr)

    async def wait(self) -> int:
        return self.returncode

    def terminate(self) -> None:
        pass

    def kill(self) -> None:
        pass


def _patch_subprocess(monkeypatch, *, proc: _FakeProc, on_run=None):
    async def _fake_create_subprocess_exec(*args, **kwargs):
        if on_run is not None:
            on_run(args, kwargs)
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_create_subprocess_exec)


async def test_happy_path_reads_solved_run(monkeypatch, isolated_data_dir: Path):
    captured: dict = {}

    def _on_run(args, kwargs):
        # The harness writes RUBIKS_RUN_ID/SESSION_ID/PROJECT into the temp
        # MCP config JSON it hands to `claude --mcp-config`. Recover them
        # from there to simulate what the server subprocess would see.
        captured["args"] = args
        cfg_idx = list(args).index("--mcp-config") + 1
        cfg_path = Path(args[cfg_idx])
        config = json.loads(cfg_path.read_text())
        env = config["mcpServers"]["cube"]["env"]
        rid = env["RUBIKS_RUN_ID"]
        sid = env["RUBIKS_SESSION_ID"]
        proj = env["RUBIKS_WORKSPACE"]
        # Replay-truthful events: scramble with a known seed, then apply the
        # exact inverse so the cube engine confirms a solved final state.
        from cube import scramble as _scramble
        from observe.paths import run_path

        scrambled, seq = _scramble(seed=11, length=6)
        inverse = " ".join(
            (m[:-1] if m.endswith("'") else (m if m.endswith("2") else m + "'"))
            for m in reversed(seq.split())
        )
        path = run_path(proj, sid, rid)
        with path.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "kind": "tool_call",
                        "tool": "scramble",
                        "args": {"length": 6, "seed": 11},
                        "result_state": scrambled.facelet,
                    }
                )
                + "\n"
            )
            f.write(
                json.dumps(
                    {
                        "kind": "tool_call",
                        "tool": "apply_moves",
                        "args": {"facelet": scrambled.facelet, "moves": inverse},
                        "result_state": _SOLVED,
                    }
                )
                + "\n"
            )

    # Stream-json: system init, two assistant turns (with thinking text),
    # and a terminal result line. The harness reads these line-by-line.
    stdout_lines = [
        json.dumps({"type": "system", "subtype": "init", "model": "claude-haiku-4-5"}).encode(),
        json.dumps(
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "text", "text": "Let me scramble the cube first."},
                        {
                            "type": "tool_use",
                            "id": "u1",
                            "name": "mcp__cube__scramble",
                            "input": {"length": 6, "seed": 11},
                        },
                    ],
                    "stop_reason": "tool_use",
                    "usage": {"input_tokens": 800, "output_tokens": 200},
                },
            }
        ).encode(),
        json.dumps(
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "thinking", "thinking": "reasoning text"},
                        {"type": "text", "text": "Now applying the inverse to solve."},
                        {
                            "type": "tool_use",
                            "id": "u2",
                            "name": "mcp__cube__apply_moves",
                            "input": {"moves": "(inverse)"},
                        },
                    ],
                    "stop_reason": "tool_use",
                    "usage": {"input_tokens": 700, "output_tokens": 200},
                },
            }
        ).encode(),
        json.dumps(
            {
                "type": "result",
                "subtype": "success",
                "total_cost_usd": 0.0123,
                "num_turns": 2,
                "usage": {"input_tokens": 1500, "output_tokens": 400},
            }
        ).encode(),
    ]
    _patch_subprocess(
        monkeypatch,
        proc=_FakeProc(returncode=0, stdout_lines=stdout_lines),
        on_run=_on_run,
    )

    cfg = RunConfig(prompt="solve the cube", workspace="default")
    result = await claude_code.run_claude_code(cfg)

    assert result.status == "solved"
    assert result.is_solved is True
    assert result.final_facelet == _SOLVED
    assert result.run_id is not None
    assert result.spent_usd == pytest.approx(0.0123)
    assert result.turns == 2
    assert "--print" in captured["args"]
    assert "--mcp-config" in captured["args"]
    assert "stream-json" in captured["args"]

    # The streamed assistant text and the terminal summary should both be
    # captured in the run JSONL — that's what the dashboard tails.
    # Easier: just walk the events by reading the run file via the run_id we got back.
    # The run is under default/<sid>/<rid>.jsonl; sid was minted by run_claude_code.
    # We can find it by globbing.
    import glob

    from observe.paths import workspaces_root

    matches = glob.glob(
        str(workspaces_root() / "default" / "sessions" / "*" / "runs" / f"{result.run_id}.jsonl")
    )
    assert matches, "run jsonl not found"
    events = [
        json.loads(line) for line in Path(matches[0]).read_text().splitlines() if line.strip()
    ]
    kinds = [e["kind"] for e in events]
    assert "model_response" in kinds
    assert "provider_summary" in kinds
    texts = [e["text"] for e in events if e["kind"] == "model_response"]
    assert any("scramble the cube" in t for t in texts)
    assert any("inverse to solve" in t for t in texts)
    thinkings = [e.get("thinking", "") for e in events if e["kind"] == "model_response"]
    assert "reasoning text" in thinkings


async def test_subprocess_failure_no_jsonl(monkeypatch, isolated_data_dir: Path):
    _patch_subprocess(
        monkeypatch,
        proc=_FakeProc(returncode=1, stderr=b"claude: not authenticated"),
    )
    cfg = RunConfig(prompt="solve", workspace="default")
    result = await claude_code.run_claude_code(cfg)
    assert result.status == "error"
    # Run id is always minted now (harness owns lifecycle), even on failure.
    assert result.run_id is not None
    assert result.error and "claude exited rc=1" in result.error


async def test_run_claude_code_propagates_cfg_run_meta_into_run_start(
    monkeypatch, isolated_data_dir: Path
):
    """run_claude_code MUST merge cfg.run_meta into run_start.meta. Without
    this, ad-hoc inline prompts launched via provider=claude_code lose the
    typed text — there is no other place to recover it. Mutation testing
    showed that dropping `**cfg.run_meta` from the start_run call survived
    every test in the suite, including the dashboard-layer tests that stub
    run_claude_code; the regression is invisible above the harness boundary,
    so it has to be caught here. We use a failing subprocess (returncode=1,
    no stdout) so the body of run_claude_code short-circuits quickly — the
    run_start is written before the subprocess is spawned, which is what
    the assertion actually targets.
    """
    import glob
    import json

    from observe.paths import workspaces_root

    _patch_subprocess(monkeypatch, proc=_FakeProc(returncode=1, stderr=b"unused"))

    cfg = RunConfig(
        prompt="rotate U twice",
        workspace="default",
        run_meta={"prompt_text": "rotate U twice", "custom_marker": "load-bearing"},
        prompt_id=None,
    )
    result = await claude_code.run_claude_code(cfg, model="claude-sonnet-4-6")
    assert result.run_id is not None

    matches = glob.glob(
        str(workspaces_root() / "default" / "sessions" / "*" / "runs" / f"{result.run_id}.jsonl")
    )
    assert matches, "run jsonl not found"
    events = [
        json.loads(line) for line in Path(matches[0]).read_text().splitlines() if line.strip()
    ]
    rs = next(e for e in events if e["kind"] == "run_start")
    meta = rs["meta"]
    # Both keys from cfg.run_meta must survive into run_start.meta.
    # Asserting on a custom marker (not just prompt_text) guards against a
    # narrow fix that only special-cases prompt_text.
    assert meta.get("prompt_text") == "rotate U twice"
    assert meta.get("custom_marker") == "load-bearing"
    # Provider/model are still merged (independent of cfg.run_meta).
    assert meta.get("provider") == "claude_code"
    assert meta.get("model") == "claude-sonnet-4-6"


async def test_external_cancel_terminates_subprocess(monkeypatch, isolated_data_dir: Path):
    """Cancelling the wrapping task during the stream-json read terminates
    the subprocess and records status='cancelled' on the run JSONL."""
    import glob

    terminated = {"called": False}

    class _BlockingReader:
        async def readline(self) -> bytes:
            await asyncio.sleep(60)
            return b""

        async def read(self, n: int = -1) -> bytes:
            return b""

    class _BlockingProc:
        returncode = 0

        def __init__(self):
            self.stdout = _BlockingReader()
            self.stderr = _BlockingReader()

        async def wait(self) -> int:
            return 0

        def terminate(self) -> None:
            terminated["called"] = True

        def kill(self) -> None:
            pass

    proc = _BlockingProc()

    async def _fake_create_subprocess_exec(*args, **kwargs):
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_create_subprocess_exec)

    cfg = RunConfig(prompt="solve", workspace="default")
    task = asyncio.create_task(claude_code.run_claude_code(cfg))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert terminated["called"] is True
    from observe.paths import workspaces_root

    matches = glob.glob(str(workspaces_root() / "default" / "sessions" / "*" / "runs" / "*.jsonl"))
    assert matches, "expected a run jsonl on disk"
    found_cancelled = False
    for m in matches:
        events = [json.loads(line) for line in Path(m).read_text().splitlines() if line.strip()]
        for e in events:
            if e.get("kind") == "run_end" and e.get("status") == "cancelled":
                found_cancelled = True
    assert found_cancelled


async def test_external_cancel_invokes_on_proc_callback(monkeypatch, isolated_data_dir: Path):
    """on_proc lets external code grab the subprocess handle for cancellation."""

    captured = {}

    class _Reader:
        async def readline(self) -> bytes:
            return b""

        async def read(self, n: int = -1) -> bytes:
            return b""

    class _Proc:
        returncode = 0

        def __init__(self):
            self.stdout = _Reader()
            self.stderr = _Reader()

        async def wait(self) -> int:
            return 0

        def terminate(self) -> None:
            pass

        def kill(self) -> None:
            pass

    proc = _Proc()

    async def _fake(*args, **kwargs):
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake)

    def grab(p):
        captured["proc"] = p

    cfg = RunConfig(prompt="solve", workspace="default")
    await claude_code.run_claude_code(cfg, on_proc=grab)
    assert captured.get("proc") is proc


async def test_binary_not_found_returns_error(monkeypatch, isolated_data_dir: Path):
    async def _raise(*a, **kw):
        raise FileNotFoundError(2, "No such file or directory: 'claude'")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _raise)
    cfg = RunConfig(prompt="solve", workspace="default")
    result = await claude_code.run_claude_code(cfg, binary="claude-not-real")
    assert result.status == "error"
    assert result.error and "claude-not-real" in result.error
