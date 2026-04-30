#!/usr/bin/env node
/**
 * Visual snapshot + layout audit for the rubiks-cube-mcp dashboard.
 *
 * Two jobs in one tool:
 *   (1) Capture PNGs across states × viewports (for design review).
 *   (2) Audit every capture for layout health (scroll-context count, page
 *       overflow, clipped interactive elements, console errors).
 *
 * Default = desktop only. Pass --mobile and/or --tablet to add those.
 *
 * Bootstrap:
 *   - Sets RUBIKS_DATA_DIR to a temp dir so we don't pollute $XDG_DATA_HOME.
 *   - Spawns `uv run --package dashboard uvicorn dashboard.app:app`.
 *   - Waits for /healthz.
 *   - Builds web/build/ first if missing.
 *   - Seeds states via `python -m harness --provider fake --scenario X --runs N`.
 *   - Runs Playwright captures + audits.
 *   - Always cleans up server + temp data dir in `finally` (unless --keep-data).
 *
 * States:
 *   - empty                  no projects yet
 *   - populated              3 sessions, none selected
 *   - session-selected       sidebar expanded, no run picked
 *   - run-streaming          mid-run capture, fake flail provider
 *   - run-detail-solved      completed perfect-solve run
 *   - run-detail-abandoned   completed flail run
 *   - disconnected           server stopped while page open
 *
 * Viewports (default desktop only):
 *   - desktop (1440)         always on
 *   - tablet  (768)          --tablet
 *   - mobile  (375)          --mobile
 *
 * Output:
 *   web/.snapshots/<label>/<state>__<viewport>.png
 *   web/.snapshots/<label>/summary.json   (full per-capture audit data)
 *   stdout: per-capture pass/fail table + final summary
 *
 * Usage:
 *   node scripts/snapshot.mjs [flags]
 *
 * Flags:
 *   --label=name          subdirectory under web/.snapshots/  (default: timestamped)
 *   --headless=true|false default true
 *   --state=<name>        capture only one state
 *   --viewport=<name>     capture only one viewport (desktop|tablet|mobile)
 *   --mobile              add the mobile viewport
 *   --tablet              add the tablet viewport
 *   --keep-data           keep RUBIKS_DATA_DIR after exit
 *   --full-page           also capture fullPage screenshots
 *   --strict              exit non-zero if any audit check fails
 *   --no-build            skip the vite build check
 */
import { mkdirSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:net";
import { chromium } from "playwright";

const __dirname = dirname(fileURLToPath(import.meta.url));
const WEB = resolve(__dirname, "..");
const REPO = resolve(WEB, "..");

const args = Object.fromEntries(
	process.argv
		.slice(2)
		.filter((a) => a.startsWith("--"))
		.map((a) => {
			const [k, v] = a.replace(/^--/, "").split("=");
			return [k, v ?? "true"];
		}),
);
const LABEL = args.label ?? `snap-${new Date().toISOString().replace(/[:.]/g, "-")}`;
const HEADLESS = args.headless !== "false";
const ONLY_STATE = args.state ?? null;
const ONLY_VIEWPORT = args.viewport ?? null;
const KEEP = "keep-data" in args;
const FULL_PAGE = "full-page" in args;
const STRICT = "strict" in args;
const SKIP_BUILD = "no-build" in args;
const ADD_MOBILE = "mobile" in args;
const ADD_TABLET = "tablet" in args;
const OUT = resolve(WEB, ".snapshots", LABEL);

const ALL_VIEWPORTS = {
	desktop: { name: "desktop", width: 1440, height: 900 },
	tablet: { name: "tablet", width: 768, height: 1024 },
	mobile: { name: "mobile", width: 375, height: 812 },
};

function selectViewports() {
	if (ONLY_VIEWPORT) {
		const v = ALL_VIEWPORTS[ONLY_VIEWPORT];
		if (!v) throw new Error(`unknown --viewport=${ONLY_VIEWPORT}; expected desktop|tablet|mobile`);
		return [v];
	}
	const vps = [ALL_VIEWPORTS.desktop];
	if (ADD_TABLET) vps.push(ALL_VIEWPORTS.tablet);
	if (ADD_MOBILE) vps.push(ALL_VIEWPORTS.mobile);
	return vps;
}

// --- helpers ----------------------------------------------------------------

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function findFreePort() {
	return new Promise((res, rej) => {
		const srv = createServer();
		srv.unref();
		srv.on("error", rej);
		srv.listen(0, () => {
			const port = srv.address().port;
			srv.close(() => res(port));
		});
	});
}

async function waitForHealth(port, timeoutMs = 15000) {
	const deadline = Date.now() + timeoutMs;
	while (Date.now() < deadline) {
		try {
			const r = await fetch(`http://127.0.0.1:${port}/healthz`);
			if (r.ok) return;
		} catch {
			// not up yet
		}
		await sleep(100);
	}
	throw new Error(`/healthz never became ready on port ${port}`);
}

function gitRev() {
	const r = spawnSync("git", ["rev-parse", "--short", "HEAD"], { cwd: REPO });
	return r.status === 0 ? r.stdout.toString().trim() : "unknown";
}

function ensureBuild() {
	if (SKIP_BUILD) return;
	const buildDir = resolve(WEB, "build");
	if (existsSync(buildDir)) return;
	console.log("[snap] web/build missing — running vite build first…");
	const r = spawnSync("npm", ["run", "build"], { cwd: WEB, stdio: "inherit" });
	if (r.status !== 0) throw new Error("vite build failed");
}

function spawnServer(port, dataDir) {
	const child = spawn(
		"uv",
		[
			"run",
			"--package",
			"dashboard",
			"uvicorn",
			"dashboard.app:app",
			"--host",
			"127.0.0.1",
			"--port",
			String(port),
			"--log-level",
			"warning",
		],
		{
			cwd: REPO,
			env: {
				...process.env,
				RUBIKS_DATA_DIR: dataDir,
				VIRTUAL_ENV: "",
				// /api/_debug/log was gated behind assert_launch_allowed in
				// d723e0b (red-team fix). The frontend posts to it on every
				// page load; without ALLOW_LAUNCH the snapshot run sees a
				// 403 in every capture and verify-ui flags every state as
				// "unexpected console error". The snapshot harness needs
				// the same trust level the test harness gets.
				RUBIKS_DASHBOARD_ALLOW_LAUNCH: "1",
			},
			stdio: ["ignore", "pipe", "pipe"],
		},
	);
	child.stdout.on("data", (d) => process.stdout.write(`[srv] ${d}`));
	child.stderr.on("data", (d) => process.stderr.write(`[srv] ${d}`));
	return child;
}

function runHarness(scenario, runs, dataDir) {
	const r = spawnSync(
		"uv",
		[
			"run",
			"python",
			"-m",
			"harness",
			"--provider",
			"fake",
			"--scenario",
			scenario,
			"--runs",
			String(runs),
		],
		{
			cwd: REPO,
			env: { ...process.env, RUBIKS_DATA_DIR: dataDir, VIRTUAL_ENV: "" },
			stdio: "pipe",
			encoding: "utf-8",
		},
	);
	if (r.status !== 0) {
		console.warn(`[snap] harness ${scenario} returned ${r.status}: ${r.stderr}`);
	}
	return r.stdout;
}

async function fetchJSON(url) {
	const r = await fetch(url);
	if (!r.ok) throw new Error(`${url} → ${r.status}`);
	return r.json();
}

async function pickFirstSession(port) {
	const sessions = await fetchJSON(`http://127.0.0.1:${port}/api/workspaces/default/sessions`);
	return sessions[0]?.session_id ?? null;
}

async function pickFirstRun(port, session) {
	const runs = await fetchJSON(
		`http://127.0.0.1:${port}/api/workspaces/default/sessions/${session}/runs`,
	);
	return runs[0]?.run_id ?? null;
}

// --- state seeders ----------------------------------------------------------

const STATES = {
	async empty() {},
	async populated({ dataDir }) {
		runHarness("perfect", 1, dataDir);
		runHarness("perfect", 1, dataDir);
		runHarness("perfect", 1, dataDir);
	},
	async "session-selected"({ dataDir }) {
		runHarness("perfect", 1, dataDir);
	},
	async "run-streaming"({ dataDir }) {
		runHarness("flail", 1, dataDir);
	},
	async "run-detail-solved"({ dataDir }) {
		runHarness("perfect", 1, dataDir);
	},
	async "run-detail-abandoned"({ dataDir }) {
		runHarness("flail", 1, dataDir);
	},
	async disconnected({ dataDir }) {
		runHarness("perfect", 1, dataDir);
	},
	async "library-prompts"({ dataDir }) {
		runHarness("perfect", 1, dataDir);
	},
	async "launcher-open"({ dataDir }) {
		runHarness("perfect", 1, dataDir);
	},
};

// --- audit ------------------------------------------------------------------

/**
 * Inspect the live page and return structured layout health. Runs in the
 * browser context. Don't import outside symbols here.
 */
async function auditPage(page) {
	return await page.evaluate(() => {
		const TESTIDS = [
			"sidebar",
			"top-bar",
			"cube-net",
			"timestrip",
			"trace-tree",
		];
		const present = Object.fromEntries(
			TESTIDS.map((id) => [id, !!document.querySelector(`[data-testid="${id}"]`)]),
		);

		// Scroll contexts: any element whose computed overflow is auto/scroll
		// AND whose content actually overflows. 0 or 1 is healthy.
		const scrollers = [];
		for (const el of document.querySelectorAll("*")) {
			const cs = getComputedStyle(el);
			const ovX = cs.overflowX;
			const ovY = cs.overflowY;
			const yScroll = (ovY === "auto" || ovY === "scroll") && el.scrollHeight - el.clientHeight > 1;
			const xScroll = (ovX === "auto" || ovX === "scroll") && el.scrollWidth - el.clientWidth > 1;
			if (yScroll || xScroll) {
				scrollers.push({
					testid: el.getAttribute("data-testid") || null,
					tag: el.tagName.toLowerCase(),
					cls: ((el.className || "") + "").slice(0, 80),
					axis: yScroll && xScroll ? "xy" : yScroll ? "y" : "x",
					rect: { w: Math.round(el.clientWidth), h: Math.round(el.clientHeight) },
					content: { w: Math.round(el.scrollWidth), h: Math.round(el.scrollHeight) },
				});
			}
		}

		// Page overflow vs viewport (independent of scroll-style)
		const docEl = document.documentElement;
		const pageOverflowX = docEl.scrollWidth - docEl.clientWidth > 1;
		const pageOverflowY = docEl.scrollHeight - docEl.clientHeight > 1;

		// Film-strip frame outline clipping: each <button> in the strip should
		// fit within its nearest overflow ancestor with at least 1px margin
		// for the outline.
		const clippedFrames = [];
		const frames = document.querySelectorAll('[data-testid="cube-film-strip"] button');
		for (const f of frames) {
			const r = f.getBoundingClientRect();
			let p = f.parentElement;
			while (p && p !== document.body) {
				const cs = getComputedStyle(p);
				const clips =
					["hidden", "auto", "scroll", "clip"].includes(cs.overflowX) ||
					["hidden", "auto", "scroll", "clip"].includes(cs.overflowY);
				if (clips) {
					const pr = p.getBoundingClientRect();
					const top = Math.round(pr.top - r.top + 1);
					const bottom = Math.round(r.bottom - pr.bottom + 1);
					const left = Math.round(pr.left - r.left + 1);
					const right = Math.round(r.right - pr.right + 1);
					const overflow = {
						top: Math.max(0, top),
						bottom: Math.max(0, bottom),
						left: Math.max(0, left),
						right: Math.max(0, right),
					};
					if (overflow.top || overflow.bottom || overflow.left || overflow.right) {
						clippedFrames.push({ overflow });
					}
					break;
				}
				p = p.parentElement;
			}
		}

		return {
			present,
			scrollers,
			pageOverflowX,
			pageOverflowY,
			clippedFrames,
			frameCount: frames.length,
			viewport: {
				docW: docEl.clientWidth,
				docH: docEl.clientHeight,
				scrollW: docEl.scrollWidth,
				scrollH: docEl.scrollHeight,
			},
		};
	});
}

// Console errors expected for specific states (one-of patterns). Each entry
// is a substring; an error matching ANY entry is allowed for that state.
// Known bits-ui + Svelte 5 portal-lifecycle pageerror fires when the dialog
// portal mounts open; functional behavior is unaffected. Allowlisted here so
// the audit doesn't false-positive.
const ALLOWED_ERROR_PATTERNS = {
	disconnected: ["WebSocket connection", "ERR_CONNECTION_REFUSED", "Failed to fetch"],
	"launcher-open": ["lifecycle_outside_component"],
};

function filterErrors(state, errors) {
	const allow = ALLOWED_ERROR_PATTERNS[state] ?? [];
	return errors.filter((e) => !allow.some((p) => e.includes(p)));
}

function evaluateAudit(audit, consoleErrors, state) {
	const failures = [];
	if (audit.scrollers.length > 1) {
		failures.push(`${audit.scrollers.length} scroll contexts (expect ≤1)`);
	}
	if (audit.pageOverflowX) {
		failures.push("page overflows horizontally");
	}
	if (audit.clippedFrames.length > 0) {
		failures.push(`${audit.clippedFrames.length}/${audit.frameCount} film-strip frames clipped`);
	}
	const unexpectedErrors = filterErrors(state, consoleErrors);
	if (unexpectedErrors.length > 0) {
		failures.push(`${unexpectedErrors.length} unexpected console error(s)`);
	}
	return failures;
}

// --- capture loop -----------------------------------------------------------

async function navForState(state, port, page, cache) {
	const base = `http://127.0.0.1:${port}/`;
	let url = base;
	if (state === "session-selected") {
		if (!cache.sid) cache.sid = await pickFirstSession(port);
		if (cache.sid) url += `?workspace=default&session=${cache.sid}`;
	} else if (
		state === "run-streaming" ||
		state === "run-detail-solved" ||
		state === "run-detail-abandoned" ||
		state === "disconnected"
	) {
		if (!cache.sid) cache.sid = await pickFirstSession(port);
		if (cache.sid && !cache.rid) cache.rid = await pickFirstRun(port, cache.sid);
		if (cache.sid && cache.rid) {
			url += `?workspace=default&session=${cache.sid}&run=${cache.rid}`;
		} else if (cache.sid) {
			url += `?workspace=default&session=${cache.sid}`;
		}
	}
	await page.goto(url, { waitUntil: state === "disconnected" ? "domcontentloaded" : "networkidle" });

	if (state === "library-prompts") {
		await page.waitForSelector('[data-testid="tab-library"]', { timeout: 5000 }).catch(() => {});
		await page.click('[data-testid="tab-library"]').catch(() => {});
		await page.waitForSelector('[data-testid="library-tab-prompts"]', { timeout: 2000 }).catch(() => {});
		await page.click('[data-testid="library-tab-prompts"]').catch(() => {});
		await sleep(300);
	} else if (state === "launcher-open") {
		await page.evaluate(() => {
			// Find the launch button in sidebar; otherwise toggle ui.launchDialogOpen.
			const btn = document.querySelector('[data-testid="launch-button"]');
			if (btn) btn.click();
		}).catch(() => {});
		await sleep(400);
	}
}

async function captureOne(browser, vp, state, port, cache) {
	const ctx = await browser.newContext({
		viewport: { width: vp.width, height: vp.height },
	});
	const page = await ctx.newPage();
	const consoleErrors = [];
	page.on("console", (m) => {
		if (m.type() === "error") consoleErrors.push(m.text());
	});
	page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));

	try {
		await navForState(state, port, page, cache);
		await sleep(state === "run-streaming" ? 600 : 900);

		const fold = `${state}__${vp.name}.png`;
		await page.screenshot({ path: resolve(OUT, fold), fullPage: false });
		const full = FULL_PAGE ? `${state}__${vp.name}__full.png` : null;
		if (full) await page.screenshot({ path: resolve(OUT, full), fullPage: true });

		const audit = await auditPage(page);
		const failures = evaluateAudit(audit, consoleErrors, state);

		return {
			state,
			viewport: vp.name,
			size: `${vp.width}x${vp.height}`,
			file: fold,
			fullFile: full,
			audit,
			consoleErrors,
			failures,
		};
	} finally {
		await ctx.close();
	}
}

// --- table renderer ---------------------------------------------------------

function pad(s, n) {
	s = String(s);
	return s.length >= n ? s : s + " ".repeat(n - s.length);
}

function renderTable(captures) {
	const cols = [
		{ k: "state", w: 22 },
		{ k: "vp", w: 9 },
		{ k: "scrollers", w: 10 },
		{ k: "pageOvX", w: 8 },
		{ k: "clipped", w: 10 },
		{ k: "consoleErr", w: 11 },
		{ k: "status", w: 8 },
	];
	const lines = [];
	lines.push(cols.map((c) => pad(c.k, c.w)).join(""));
	lines.push(cols.map((c) => "─".repeat(c.w - 1) + " ").join(""));
	for (const c of captures) {
		const row = {
			state: c.state,
			vp: c.viewport,
			scrollers: c.audit.scrollers.length,
			pageOvX: c.audit.pageOverflowX ? "yes" : "—",
			clipped: `${c.audit.clippedFrames.length}/${c.audit.frameCount}`,
			consoleErr: c.consoleErrors.length,
			status: c.failures.length === 0 ? "✓" : "✗",
		};
		lines.push(cols.map((col) => pad(row[col.k], col.w)).join(""));
	}
	return lines.join("\n");
}

// --- main -------------------------------------------------------------------

async function main() {
	mkdirSync(OUT, { recursive: true });
	ensureBuild();

	const ts = Date.now();
	const dataDir = `/tmp/rubiks-snap-${ts}`;
	mkdirSync(dataDir, { recursive: true });

	let server = null;
	let browser = null;
	const captures = [];
	let port = null;

	try {
		port = await findFreePort();
		console.log(`[snap] starting server on port ${port}, data=${dataDir}`);
		server = spawnServer(port, dataDir);
		await waitForHealth(port);

		browser = await chromium.launch({ headless: HEADLESS });

		// `disconnected` always last so we don't have to restart the server.
		const allStates = Object.keys(STATES).filter((s) => s !== "disconnected");
		allStates.push("disconnected");
		const stateNames = ONLY_STATE ? [ONLY_STATE] : allStates;
		const viewports = selectViewports();
		console.log(`[snap] viewports: ${viewports.map((v) => v.name).join(", ")}`);

		const cache = { sid: null, rid: null };

		for (const state of stateNames) {
			console.log(`[snap] state=${state}`);
			await STATES[state]({ dataDir });

			if (state === "disconnected") {
				// Disconnected is special: open one page WHILE server is alive,
				// then stop server, then resize across viewports + capture.
				const startVp = viewports[0];
				const ctx = await browser.newContext({
					viewport: { width: startVp.width, height: startVp.height },
				});
				const page = await ctx.newPage();
				const consoleErrors = [];
				page.on("console", (m) => {
					if (m.type() === "error") consoleErrors.push(m.text());
				});
				page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
				try {
					await navForState(state, port, page, cache);
					await sleep(600);
					if (server && !server.killed) {
						server.kill("SIGTERM");
						await sleep(300);
						if (!server.killed) server.kill("SIGKILL");
					}
					await sleep(2500); // let WS detect close + ui update
					for (const vp of viewports) {
						await page.setViewportSize({ width: vp.width, height: vp.height });
						await sleep(200);
						const fold = `${state}__${vp.name}.png`;
						await page.screenshot({ path: resolve(OUT, fold), fullPage: false });
						const audit = await auditPage(page);
						const failures = evaluateAudit(audit, consoleErrors, state);
						const c = {
							state,
							viewport: vp.name,
							size: `${vp.width}x${vp.height}`,
							file: fold,
							fullFile: null,
							audit,
							consoleErrors: consoleErrors.slice(),
							failures,
						};
						captures.push(c);
						console.log(
							`[snap]   ${pad(vp.name, 9)} ${failures.length === 0 ? "✓" : "✗  " + failures.join("; ")}`,
						);
					}
				} finally {
					await ctx.close();
				}
				continue;
			}

			for (const vp of viewports) {
				try {
					const c = await captureOne(browser, vp, state, port, cache);
					captures.push(c);
					if (c.failures.length === 0) {
						console.log(`[snap]   ${pad(vp.name, 9)} ✓`);
					} else {
						console.log(`[snap]   ${pad(vp.name, 9)} ✗  ${c.failures.join("; ")}`);
					}
				} catch (e) {
					console.log(`[snap]   ${pad(vp.name, 9)} ! capture failed: ${e.message}`);
					captures.push({
						state,
						viewport: vp.name,
						size: `${vp.width}x${vp.height}`,
						error: String(e.message || e),
						failures: ["capture threw"],
						audit: { scrollers: [], pageOverflowX: false, pageOverflowY: false, clippedFrames: [], frameCount: 0, present: {} },
						consoleErrors: [],
					});
				}
			}
		}

		writeFileSync(
			resolve(OUT, "summary.json"),
			JSON.stringify(
				{
					label: LABEL,
					capturedAt: new Date().toISOString(),
					gitRev: gitRev(),
					dataDir,
					viewports,
					states: stateNames,
					captures,
				},
				null,
				2,
			),
		);

		console.log(`\n[snap] ${OUT}`);
		console.log(`[snap] ${captures.length} capture${captures.length === 1 ? "" : "s"}\n`);
		console.log(renderTable(captures));

		const failed = captures.filter((c) => c.failures.length > 0);
		if (failed.length === 0) {
			console.log(`\n[verify] PASS — all ${captures.length} captures clean.`);
		} else {
			console.log(`\n[verify] FAIL — ${failed.length}/${captures.length} captures with issues:`);
			for (const c of failed) {
				console.log(`  ${c.state}/${c.viewport}: ${c.failures.join("; ")}`);
			}
			if (STRICT) process.exitCode = 1;
		}
	} finally {
		if (browser) {
			try {
				await browser.close();
			} catch {}
		}
		if (server && !server.killed) {
			try {
				server.kill("SIGTERM");
				await sleep(200);
				if (!server.killed) server.kill("SIGKILL");
			} catch {}
		}
		if (!KEEP) {
			try {
				rmSync(dataDir, { recursive: true, force: true });
			} catch {}
		} else {
			console.log(`[snap] kept data dir: ${dataDir}`);
		}
	}
}

main().catch((e) => {
	console.error(e);
	process.exit(1);
});
