# Strip VIRTUAL_ENV from sub-command env so `uv run` doesn't warn about the
# shell's system-Python venv on every call. uv always uses ./.venv.
unexport VIRTUAL_ENV

.PHONY: check test test-fast test-differential test-all verify-cube verify-ui serve mcp dev-web build-web snapshot replay clean harness-real solver-fast

check:
	uv run ruff check .
	uv run ruff format --check .
	$(MAKE) verify-cube

test:
	uv run pytest -q

test-fast:
	uv run pytest -q -m "not differential"

test-differential:
	uv run pytest -m differential -q

test-all:
	uv run pytest -q

verify-cube:
	uv run python scripts/verify_cube_claims.py

serve:
	# RUBIKS_DASHBOARD_ALLOW_LAUNCH=1 is required for ANY mutating endpoint
	# (POST/PUT/DELETE on /api/workspaces, /runs, /prompts, /agents). The
	# default-off stance lives in dashboard.control.assert_launch_allowed
	# to guard against an unauthenticated listener accepting commands —
	# but `make serve` is the documented local dev entrypoint, so we set
	# it here. Without this, "+ New workspace" / launches / deletes 403
	# silently and the dashboard reads as broken.
	RUBIKS_DASHBOARD_ALLOW_LAUNCH=1 \
	  uv run --package dashboard uvicorn dashboard.app:app --port 8000 --reload

# Replay the canonical tape into a fresh data dir + dashboard. Default pacing
# is paced for human study (each event waits ≥1s, original-relative cadence
# preserved on top). Override with `make replay SPEED=1 MIN_DELAY=0` for
# real-time fidelity, or `SPEED=2` to fast-forward.
SPEED ?= 1.0
MIN_DELAY ?= 1.0
replay:
	@RUBIKS_DATA_DIR=/tmp/rubiks-replay-$$$$ \
	  uv run --package dashboard python -m dashboard.replay \
	  web/.tapes/openai-gpt4o-mini.jsonl \
	  --speed=$(SPEED) --min-delay=$(MIN_DELAY)

mcp:
	uv run --package mcp_server python -m mcp_server

dev-web:
	npm --prefix web run dev

build-web:
	npm --prefix web run build

# Visual snapshot sweep for design-critique. Captures 7 dashboard states at 5
# viewports each (phone/tablet/narrow/normal/wide) → web/.snapshots/<label>/.
# Pass LABEL=name to override the auto-timestamped label.
snapshot:
	node web/scripts/snapshot.mjs $(if $(LABEL),--label=$(LABEL),)

# Layout-health audit using the same script. Same captures as `snapshot`, but
# exits non-zero if any check fails (multiple scroll contexts, page overflow,
# clipped frames, console errors). Use after a UI change to catch CSS-plumbing
# regressions before the design-critique skill ever sees them.
verify-ui:
	node web/scripts/snapshot.mjs --label=verify --strict

clean:
	rm -rf .pytest_cache .ruff_cache .venv build dist
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf web/build web/.svelte-kit web/node_modules

harness-real:
	@test -n "$$OPENAI_API_KEY" || (echo "OPENAI_API_KEY not set. Try:  set -a && source ~/Projects/language/.env && set +a" && exit 1)
	uv run python -m harness --provider openai --model gpt-4o-mini --runs 1 --turns 20 --budget 0.05

# Optional: rebuild the kociemba C extension from source against your machine's
# architecture. Solver goes from ~1s/solve (pure-Python fallback) to <1ms/solve.
# Prereq on macOS: `xcode-select --install` (one-time). Linux: build-essential.
# Windows: MSVC build tools. The repo works without this; it's purely a
# performance opt-in for developers who want native solver speed.
solver-fast:
	uv pip install --no-binary kociemba kociemba --force-reinstall
	@echo
	@echo "kociemba C extension rebuilt. Verify by running: make test"
	@echo "(Solver-touching tests should be noticeably faster.)"
