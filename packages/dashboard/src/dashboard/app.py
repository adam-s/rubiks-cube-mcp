"""FastAPI app construction."""

from __future__ import annotations

import contextlib
import logging
import time
from pathlib import Path

import observe
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from observe.workspaces import workspaces_root

from dashboard.api import _orchestrator_service, _workspace_store, router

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
