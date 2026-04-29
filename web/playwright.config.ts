import { defineConfig, devices } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// Per-run isolated data dir. The dashboard auto-creates anything missing
// underneath, so the tests start with a clean workspace and can leave runs
// behind without polluting ~/.local/share/rubiks-cube-mcp.
const E2E_DATA_DIR = mkdtempSync(join(tmpdir(), "rubiks-e2e-"));

// Re-export the data dir to the test process so specs that need to plant
// pre-backend fixtures (e.g. cold-load-no-errors plants legacy-shape JSON
// to pin the schema-tolerance contract) can find the dir without parsing
// the closure or duplicating mkdtemp logic. Set early so config-time
// resolution sees it.
process.env.PW_E2E_DATA_DIR = E2E_DATA_DIR;

// Fixed ports outside the project's other defaults: 8000 (dev backend),
// 8765 (replay daemon), 5173 (dev vite). 8766 / 5175 keep e2e isolated
// and let `make serve` / `make replay` keep running alongside.
const BACKEND_PORT = 8766;
const FRONTEND_PORT = 5177;

export default defineConfig({
	testDir: "./e2e",
	timeout: 30_000,
	expect: { timeout: 5_000 },
	fullyParallel: false,
	workers: 1,
	reporter: [["list"]],
	use: {
		baseURL: `http://127.0.0.1:${FRONTEND_PORT}`,
		trace: "retain-on-failure",
	},
	projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
	webServer: [
		{
			// Backend: dashboard FastAPI on its own port. Repo-root cwd because
			// `uv run --package dashboard` resolves the workspace from there.
			command: `uv run --package dashboard uvicorn dashboard.app:app --port ${BACKEND_PORT}`,
			cwd: "..",
			url: `http://127.0.0.1:${BACKEND_PORT}/healthz`,
			timeout: 60_000,
			reuseExistingServer: false,
			env: {
				RUBIKS_DASHBOARD_ALLOW_LAUNCH: "1",
				RUBIKS_DATA_DIR: E2E_DATA_DIR,
				RUBIKS_DEBUG: "0",
			},
			stdout: "pipe",
			stderr: "pipe",
		},
		{
			// Frontend: vite dev with the proxy pointed at the e2e backend port.
			// VITE_E2E_BACKEND lets vite.config.ts route /api + /ws there for
			// this run only; production and `pnpm dev` keep the default 8000.
			// `--host 127.0.0.1` forces an IPv4 bind so Playwright's
			// `url: http://127.0.0.1:...` healthcheck doesn't race a v6 listener.
			command: `pnpm dev --host 127.0.0.1 --port ${FRONTEND_PORT} --strictPort`,
			url: `http://127.0.0.1:${FRONTEND_PORT}`,
			timeout: 60_000,
			reuseExistingServer: false,
			env: {
				VITE_E2E_BACKEND: `http://127.0.0.1:${BACKEND_PORT}`,
			},
			stdout: "pipe",
			stderr: "pipe",
		},
	],
});
