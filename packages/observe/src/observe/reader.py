"""Read JSONL events from workspace/session/run files."""

from __future__ import annotations

import json
from typing import Any

from observe.paths import _safe_slug, run_path, runs_dir, session_dir, workspace_dir, workspaces_root


_SENTINEL_NAMES = frozenset({"null", "undefined", "none", "NaN"})


def _is_safe_dir(p) -> bool:  # type: ignore[no-untyped-def]
    if not p.is_dir():
        return False
    if p.name in _SENTINEL_NAMES:
        return False
    try:
        _safe_slug(p.name)
    except ValueError:
        return False
    return True


def list_workspaces() -> list[str]:
    root = workspaces_root()
    return sorted(p.name for p in root.iterdir() if _is_safe_dir(p))


def list_sessions(workspace: str) -> list[dict[str, Any]]:
    sroot = workspace_dir(workspace) / "sessions"
    if not sroot.exists():
        return []
    out: list[dict[str, Any]] = []
    for s in sroot.iterdir():
        if not _is_safe_dir(s):
            continue
        meta_path = s / "session.meta.json"
        started_ns: int | None = None
        if meta_path.exists():
            try:
                started_ns = json.loads(meta_path.read_text("utf-8")).get("started_ns")
            except Exception:
                started_ns = None
        rdir = s / "runs"
        n_runs = sum(1 for _ in rdir.glob("*.jsonl")) if rdir.exists() else 0
        out.append({"session_id": s.name, "started_ns": started_ns, "n_runs": n_runs})
    out.sort(key=lambda d: d["started_ns"] or 0, reverse=True)
    return out


def _summarize(p) -> dict[str, Any]:
    rid = p.stem
    started_ns = None
    status = "active"
    n = 0
    meta: dict[str, Any] = {}
    cost_usd = 0.0
    turns = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        n += 1
        obj = json.loads(line)
        kind = obj.get("kind")
        if kind == "run_start":
            started_ns = obj.get("ts_ns")
            m = obj.get("meta") or {}
            if isinstance(m, dict):
                # Surface a small fixed set + any other scalar meta keys
                # (sweep axes land here as e.g. seed/temperature/max_turns).
                meta = {
                    "provider": m.get("provider"),
                    "model": m.get("model"),
                    "agent_id": m.get("agent_id"),
                    "sweep_id": m.get("sweep_id"),
                }
                for k, v in m.items():
                    if k in meta or k == "env":
                        continue
                    if isinstance(v, (str, int, float, bool)) or v is None:
                        meta[k] = v
        elif kind == "run_end":
            status = obj.get("status", "ended")
        elif kind == "model_response":
            t = obj.get("turn")
            if isinstance(t, int) and t > turns:
                turns = t
            try:
                cost_usd += float(obj.get("cost_delta_usd") or 0.0)
            except (TypeError, ValueError):
                pass
        elif kind == "provider_summary":
            t = obj.get("num_turns")
            if isinstance(t, int) and t > turns:
                turns = t
            try:
                cost_usd += float(obj.get("total_cost_usd") or 0.0)
            except (TypeError, ValueError):
                pass
    # Surface aggregates inside `meta` so the sidebar's RunRow (which already
    # reads `meta.cost_usd` / `meta.n_turns`) lights up without per-row API
    # calls. Same JSONL scan, just more accumulators.
    meta["cost_usd"] = cost_usd
    meta["n_turns"] = turns
    return {"run_id": rid, "started_ns": started_ns, "status": status, "n_events": n, "meta": meta}


def list_runs(workspace: str, session_id: str) -> list[dict[str, Any]]:
    rdir = runs_dir(workspace, session_id)
    if not rdir.exists():
        return []
    paths = sorted(rdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [_summarize(p) for p in paths]


def read_events(workspace: str, session_id: str, run_id: str) -> list[dict[str, Any]]:
    p = run_path(workspace, session_id, run_id)
    if not p.exists():
        raise FileNotFoundError(f"run not found: {workspace}/{session_id}/{run_id}")
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def summarize_run(workspace: str, session_id: str, run_id: str) -> dict[str, Any]:
    """Derive a run-level summary from the JSONL event stream.

    Single pass. Aggregates status, turn count, token totals, cost, tool-call
    counts, duration, and the model/provider stamped onto run_start.meta.
    """
    p = run_path(workspace, session_id, run_id)
    if not p.exists():
        raise FileNotFoundError(f"run not found: {workspace}/{session_id}/{run_id}")

    started_ns: int | None = None
    ended_ns: int | None = None
    status = "active"
    run_meta: dict[str, Any] = {}
    is_solved_flag = False
    final_facelet: str | None = None
    turns = 0
    tokens_in = 0
    tokens_out = 0
    cost_usd = 0.0
    tool_call_count = 0
    tool_call_errors = 0
    model: str | None = None
    provider: str | None = None
    last_result_state: str | None = None

    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        e = json.loads(line)
        kind = e.get("kind")
        if kind == "run_start":
            started_ns = e.get("ts_ns")
            meta = e.get("meta") or {}
            if isinstance(meta, dict):
                model = meta.get("model") or model
                provider = meta.get("provider") or provider
                run_meta = meta
            else:
                run_meta = {}
        elif kind == "run_end":
            ended_ns = e.get("ts_ns")
            status = e.get("status", status)
            if "final_facelet" in e:
                final_facelet = e["final_facelet"]
            if "is_solved" in e:
                is_solved_flag = bool(e["is_solved"])
        elif kind == "tool_call":
            tool_call_count += 1
            if e.get("ok") is False:
                tool_call_errors += 1
            rs = e.get("result_state")
            if isinstance(rs, str):
                last_result_state = rs
        elif kind == "model_response":
            t = e.get("turn")
            if isinstance(t, int) and t > turns:
                turns = t
            tokens_in += int(e.get("in_tokens") or 0)
            tokens_out += int(e.get("out_tokens") or 0)
            try:
                cost_usd += float(e.get("cost_delta_usd") or 0.0)
            except (TypeError, ValueError):
                pass
        elif kind == "provider_summary":
            n = e.get("num_turns")
            if isinstance(n, int) and n > turns:
                turns = n
            tokens_in += int(e.get("in_tokens") or 0)
            tokens_out += int(e.get("out_tokens") or 0)
            try:
                cost_usd += float(e.get("total_cost_usd") or 0.0)
            except (TypeError, ValueError):
                pass

    if final_facelet is None and last_result_state is not None:
        final_facelet = last_result_state

    duration_ms: int | None = None
    if started_ns is not None and ended_ns is not None:
        duration_ms = (ended_ns - started_ns) // 1_000_000

    return {
        "run_id": run_id,
        "workspace": workspace,
        "session_id": session_id,
        "status": status,
        "is_solved": is_solved_flag,
        "final_facelet": final_facelet,
        "turns": turns,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": cost_usd,
        "tool_call_count": tool_call_count,
        "tool_call_errors": tool_call_errors,
        "started_ns": started_ns,
        "ended_ns": ended_ns,
        "duration_ms": duration_ms,
        "model": model,
        "provider": provider,
        "prompt_id": run_meta.get("prompt_id"),
        "prompt_version_id": run_meta.get("prompt_version_id"),
        "agent_id": run_meta.get("agent_id"),
        "parent_run_id": run_meta.get("parent_run_id"),
        "sweep_id": run_meta.get("sweep_id"),
    }


__all__ = [
    "list_workspaces",
    "list_sessions",
    "list_runs",
    "read_events",
    "session_dir",
    "summarize_run",
]
