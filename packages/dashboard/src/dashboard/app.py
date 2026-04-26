"""FastAPI app construction."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from dashboard.api import router

log = logging.getLogger("dashboard")

# Repo-root-relative path to the Svelte build. The dashboard is normally
# launched from the repo root via `make serve`.
WEB_BUILD = Path("web/build")

app = FastAPI(title="rubiks-cube-mcp dashboard")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(ValueError)
async def _value_error_to_400(_req: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(router)

# Mount the Svelte static build last so /api/* and /healthz win.
if WEB_BUILD.exists():
    app.mount("/", StaticFiles(directory=str(WEB_BUILD), html=True), name="web")
else:
    log.info("web/build not found; skipping static mount (run `make build-web`).")
