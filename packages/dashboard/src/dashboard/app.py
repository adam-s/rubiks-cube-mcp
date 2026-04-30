"""FastAPI app construction."""

from __future__ import annotations

import contextlib
import logging
import os
import time
from pathlib import Path


def _autoload_dotenv(start_path: Path | None = None) -> None:
    """Best-effort auto-load of `.env` from the repo root.

    The launch validator at control.py:455 needs OPENAI_API_KEY in
    `os.environ` to allow openai-provider runs. Pre-fix, every user
    had to remember the `set -a && source .env && set +a && make
    serve` incantation; the error message itself recommended that
    workaround. This loader removes the workaround — `make serve`
    just works as long as a `.env` exists at the repo root.

    Discovery walks up from `start_path` (default: process CWD)
    until a `.env` is found OR the filesystem root is hit. Also
    walks up from this file's directory as a fallback (useful for
    non-standard invocations like `cd packages/dashboard && uv run
    ...` where CWD is wrong but the package source is in the same
    repo).

    Format: standard KEY=VALUE lines. `#`-prefixed and blank lines
    are skipped. Surrounding single or double quotes on the value
    are stripped. **Existing environment values win** so an explicit
    `OPENAI_API_KEY=foo make serve` still beats `.env`.

    `start_path` exists primarily for tests so they can point the
    loader at a tmp_path without their .env being shadowed by the
    real repo .env that this file sits inside.

    No new dependency — the format is tiny enough that stdlib
    handles it cleanly. Calling python-dotenv would be heavier
    and add a wheel for one feature.
    """
    candidates: list[Path] = []
    cwd_root = (start_path or Path.cwd()).resolve()
    for parent in [cwd_root, *cwd_root.parents]:
        candidates.append(parent / ".env")
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidates.append(parent / ".env")

    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen or not candidate.is_file():
            seen.add(candidate)
            continue
        seen.add(candidate)
        try:
            for raw in candidate.read_text("utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                # Tolerate `export KEY=VALUE` for shell-rc style files.
                if line.startswith("export "):
                    line = line[len("export ") :].lstrip()
                key, sep, value = line.partition("=")
                if not sep:
                    continue
                key = key.strip()
                if not key or key in os.environ:
                    continue
                value = value.strip()
                # Strip surrounding quotes if balanced; leave inner content
                # intact so a value like "abc = def" survives.
                if (
                    len(value) >= 2
                    and value[0] == value[-1]
                    and value[0] in ('"', "'")
                ):
                    value = value[1:-1]
                os.environ[key] = value
        except Exception:  # noqa: BLE001
            # Malformed `.env` shouldn't prevent the dashboard from
            # booting — the validator at control.py will still surface
            # a clear 400 if a critical key is missing.
            continue
        # First readable .env wins; don't merge across multiple.
        return


_autoload_dotenv()


import observe  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from observe.workspaces import workspaces_root  # noqa: E402

from dashboard.api import _orchestrator_service, _workspace_store, router  # noqa: E402

log = logging.getLogger("dashboard")

# Repo-root-relative path to the Svelte build. The dashboard is normally
# launched from the repo root via `make serve`.
WEB_BUILD = Path("web/build")

# Stale-tmp sweeper threshold. `write_temp + os.replace` leaves
# `<id>.notes.json.tmp` / `workspace.json.tmp` if the process is signaled
# mid-write. Anything older than this on startup is dead.
_TMP_STALE_SECONDS = 10.0


def sweep_stale_tmp_files(root: Path, *, now: float | None = None) -> int:
    """Unlink `*.tmp` files under `root` older than _TMP_STALE_SECONDS.

    Returns the number unlinked. Live writers complete in milliseconds, so
    a 10s age threshold cannot collide with an in-flight rename.
    """
    if not root.exists():
        return 0
    cutoff = (now if now is not None else time.time()) - _TMP_STALE_SECONDS
    removed = 0
    for p in root.rglob("*.tmp"):
        try:
            if not p.is_file():
                continue
            if p.stat().st_mtime <= cutoff:
                p.unlink()
                removed += 1
        except FileNotFoundError:
            continue
        except OSError:
            log.warning("failed to sweep stale tmp file: %s", p, exc_info=True)
    return removed


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI):
    # Seed the `default` workspace once at startup so any first-route hit
    # (including POST /api/workspaces/foo) finds it already present.
    try:
        _workspace_store.ensure("default", name="default")
    except Exception:  # noqa: BLE001
        log.warning("failed to seed default workspace at startup", exc_info=True)
    # Sweep any stale .tmp files left over from a prior signal-interrupted write.
    try:
        sweep_stale_tmp_files(workspaces_root())
    except Exception:  # noqa: BLE001
        log.warning("startup tmp sweep failed", exc_info=True)
    # Phase 3: reconcile the per-workspace run index. Any workspace whose
    # `runs.index.json` is missing or whose `.runs.index.dirty` marker is
    # set gets a fresh rebuild from disk. Skipped per-workspace failures
    # don't block startup.
    try:
        from observe import run_index
        from observe.reader import list_workspaces

        for ws in list_workspaces():
            try:
                rebuilt = run_index.reconcile_on_startup(ws)
                if rebuilt:
                    log.info("reconciled run index for workspace=%s", ws)
            except Exception:  # noqa: BLE001
                log.warning("run index reconcile failed for ws=%s", ws, exc_info=True)
    except Exception:  # noqa: BLE001
        log.warning("startup run-index reconcile failed", exc_info=True)
    # Crash-recovery sweep for evolution loops. Any loop whose on-disk
    # status is `running` but has no in-process task and was started
    # > 5 minutes ago is reaped as `failed/crash_recovery` so the
    # frontend doesn't show a phantom kill switch on a loop that has
    # no task to cancel.
    try:
        from observe.reader import list_workspaces

        reaped = _orchestrator_service.recover_stale_loops(
            workspaces=list_workspaces()
        )
        if reaped:
            log.info("crash-recovery reaped %d stale loop(s)", len(reaped))
    except Exception:  # noqa: BLE001
        log.warning("startup crash-recovery sweep failed", exc_info=True)
    yield


app = FastAPI(title="rubiks-cube-mcp dashboard", lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ValueError)
async def _value_error_to_400(_req: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def _pydantic_validation_to_400(_req: Request, exc: RequestValidationError) -> JSONResponse:
    """Convert Pydantic body-validation 422s into 400s with the same
    `{detail}` shape clients already expect from the rest of the API.
    Phase 2 swapped manual `if not isinstance(...)` checks for Pydantic
    models; this handler keeps the wire-level status code unchanged so
    existing tests and clients don't have to learn 422.
    """
    return JSONResponse(status_code=400, content={"detail": exc.errors()})


@app.middleware("http")
async def _telemetry(request: Request, call_next):
    """One observe.log() line per request — fuses with the TS-side timeline."""
    start = time.monotonic()
    method = request.method
    path = request.url.path
    # Skip our own ingest route to prevent log feedback loops.
    if path == "/api/_debug/log":
        return await call_next(request)
    try:
        response = await call_next(request)
    except Exception as e:  # noqa: BLE001
        observe.log_err("dashboard.http", f"{method} {path}", e)
        raise
    ms = (time.monotonic() - start) * 1000.0
    observe.log(
        "dashboard.http",
        f"{method} {path}",
        {"status": response.status_code, "ms": round(ms, 2)},
    )
    return response


app.include_router(router)

# Mount the Svelte static build last so /api/* and /healthz win.
if WEB_BUILD.exists():
    app.mount("/", StaticFiles(directory=str(WEB_BUILD), html=True), name="web")
else:
    log.info("web/build not found; skipping static mount (run `make build-web`).")
