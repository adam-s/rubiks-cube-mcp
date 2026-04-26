#!/usr/bin/env node
/**
 * probe.mjs — Playwright driver for UI bug reproduction.
 *
 * A trimmed sibling of `snapshot.mjs`. Same chromium-launch + console-tap
 * pattern, but assumes the dashboard is already running and emits a
 * uniform JSONL trace to stdout instead of capturing PNGs:
 *
 *   {ts_ns, src:"probe", loc, msg, data}              — each step result
 *   {ts_ns, src:"ts",    loc:"console",     msg, data} — browser console
 *   {ts_ns, src:"ts",    loc:"pageerror",   level:"error", msg, data}
 *   {ts_ns, src:"net",   loc:"GET /path",   msg:"request"|"response", data}
 *
 * That envelope matches `observe/debug.py` and `web/src/lib/debug.ts`,
 * so a single timeline view fuses everything by `ts_ns`.
 *
 * Usage:
 *
 *   node web/scripts/probe.mjs --steps=path/to/steps.json
 *   node web/scripts/probe.mjs --steps=- < steps.json
 *
 * Flags:
 *
 *   --steps=<path|->         JSON array of {goto|click|waitFor|fill|...}
 *   --base=<url>             default http://127.0.0.1:8000
 *   --headed                 run with a visible browser
 *   --intercept-network      log every /api/* request and response body
 *   --out=<path>             default stdout
 *   --timeout=<ms>           default 5000 per step
 */

import { readFile, writeFile } from "node:fs/promises";
import { chromium } from "playwright";
import process from "node:process";

const argv = process.argv.slice(2);
function flag(name, fallback) {
	const eq = argv.find((a) => a.startsWith(`--${name}=`));
	if (eq) return eq.slice(name.length + 3);
	if (argv.includes(`--${name}`)) return true;
	return fallback;
}

const STEPS = flag("steps", null);
const BASE = flag("base", "http://127.0.0.1:8000");
const HEADED = flag("headed", false) === true;
const INTERCEPT = flag("intercept-network", false) === true;
const OUT = flag("out", null);
const STEP_TIMEOUT = Number(flag("timeout", 5000));
// Viewport WxH; default is desktop. Agents debugging mobile bugs can pass
// e.g. `--viewport=390x844`. Smaller viewports also yield smaller default
// screenshots, which is gentler on LLM context.
const VIEWPORT = (() => {
	const v = flag("viewport", "1440x900");
	const m = String(v).match(/^(\d+)x(\d+)$/);
	if (!m) {
		process.stderr.write(`bad --viewport=${v} (expected WIDTHxHEIGHT)\n`);
		process.exit(2);
	}
	return { width: Number(m[1]), height: Number(m[2]) };
})();

if (!STEPS) {
	process.stderr.write("usage: probe.mjs --steps=<path|-> [--base=URL] [--headed] [--intercept-network] [--out=PATH]\n");
	process.exit(2);
}

// --- Output sink ----------------------------------------------------------

const outChunks = [];
function emit(line) {
	const json = JSON.stringify(line) + "\n";
	if (OUT) outChunks.push(json);
	else process.stdout.write(json);
}

function nowNs() {
	const [s, ns] = process.hrtime();
	// hrtime is monotonic since process start, not epoch. Use Date.now() for
	// epoch alignment with browser timeOrigin and the Python ts_ns.
	return Date.now() * 1_000_000 + ns % 1_000_000;
}

// --- Steps ---------------------------------------------------------------

async function readSteps() {
	const raw = STEPS === "-"
		? await readStdin()
		: await readFile(STEPS, "utf-8");
	let parsed;
	try {
		parsed = JSON.parse(raw);
	} catch (e) {
		throw new Error(`steps JSON parse error: ${e.message}`);
	}
	if (!Array.isArray(parsed)) throw new Error("steps must be a JSON array");
	return parsed;
}

async function readStdin() {
	const chunks = [];
	for await (const c of process.stdin) chunks.push(c);
	return Buffer.concat(chunks).toString("utf-8");
}

async function runStep(page, step, idx) {
	const loc = `step.${idx}`;
	const start = Date.now();
	try {
		if (step.goto !== undefined) {
			const url = step.goto.startsWith("http") ? step.goto : `${BASE}${step.goto}`;
			await page.goto(url, { waitUntil: "networkidle", timeout: STEP_TIMEOUT });
			emit({ ts_ns: nowNs(), src: "probe", loc, msg: "goto", data: { url, ms: Date.now() - start } });
			return;
		}
		if (step.click !== undefined) {
			await page.click(step.click, { timeout: STEP_TIMEOUT });
			emit({ ts_ns: nowNs(), src: "probe", loc, msg: "click", data: { selector: step.click, ms: Date.now() - start } });
			return;
		}
		if (step.fill !== undefined) {
			await page.fill(step.fill, step.value ?? "", { timeout: STEP_TIMEOUT });
			emit({ ts_ns: nowNs(), src: "probe", loc, msg: "fill", data: { selector: step.fill, value: step.value, ms: Date.now() - start } });
			return;
		}
		if (step.waitFor !== undefined) {
			await page.waitForSelector(step.waitFor, { timeout: step.timeout ?? STEP_TIMEOUT });
			emit({ ts_ns: nowNs(), src: "probe", loc, msg: "waitFor", data: { selector: step.waitFor, ms: Date.now() - start } });
			return;
		}
		if (step.evaluate !== undefined) {
			const result = await page.evaluate(step.evaluate);
			emit({ ts_ns: nowNs(), src: "probe", loc, msg: "evaluate", data: { expr: step.evaluate, result, ms: Date.now() - start } });
			return;
		}
		if (step.screenshot !== undefined) {
			// Three capture modes, in priority order:
			//   element  — crop to a single element's bbox (smallest, sharpest;
			//              best for LLM consumption — focuses attention).
			//   region   — crop to {x,y,width,height} viewport-space rect.
			//   fullPage — capture the entire scrollable page (largest).
			//   default  — current viewport.
			//
			// `padding` (px) expands the element's bbox so its surrounding
			// context is visible. Default 8 px.
			let buf;
			let captured;
			if (step.element) {
				const locator = page.locator(step.element).first();
				const handle = await locator.elementHandle({ timeout: STEP_TIMEOUT });
				if (!handle) throw new Error(`element not found: ${step.element}`);
				const box = await handle.boundingBox();
				if (!box) throw new Error(`element not visible: ${step.element}`);
				const pad = step.padding ?? 8;
				buf = await page.screenshot({
					clip: {
						x: Math.max(0, box.x - pad),
						y: Math.max(0, box.y - pad),
						width: box.width + pad * 2,
						height: box.height + pad * 2,
					},
				});
				captured = { mode: "element", selector: step.element, box };
			} else if (step.region) {
				buf = await page.screenshot({ clip: step.region });
				captured = { mode: "region", region: step.region };
			} else if (step.fullPage) {
				buf = await page.screenshot({ fullPage: true });
				captured = { mode: "fullPage" };
			} else {
				buf = await page.screenshot();
				captured = { mode: "viewport" };
			}
			emit({
				ts_ns: nowNs(),
				src: "probe",
				loc,
				msg: "screenshot",
				data: { path: step.screenshot, bytes: buf.length, ...captured },
			});
			if (typeof step.screenshot === "string") {
				await writeFile(step.screenshot, buf);
			}
			return;
		}
		if (step.sleep !== undefined) {
			await new Promise((r) => setTimeout(r, step.sleep));
			emit({ ts_ns: nowNs(), src: "probe", loc, msg: "sleep", data: { ms: step.sleep } });
			return;
		}
		emit({ ts_ns: nowNs(), src: "probe", loc, msg: "unknown_step", level: "error", data: { step } });
	} catch (err) {
		emit({
			ts_ns: nowNs(),
			src: "probe",
			loc,
			msg: "error",
			level: "error",
			data: { kind: Object.keys(step)[0], error: err.message, ms: Date.now() - start },
		});
		throw err;
	}
}

// --- Main ----------------------------------------------------------------

async function main() {
	const steps = await readSteps();
	const browser = await chromium.launch({ headless: !HEADED });
	const ctx = await browser.newContext({ viewport: VIEWPORT });
	const page = await ctx.newPage();

	page.on("console", (m) => {
		// Skip the `[loc] msg ... ######` lines our own debug.ts emits — they
		// already arrive via /api/_debug/log → debug.jsonl, no need to double
		// up. Pass everything else through.
		const text = m.text();
		if (text.includes("######")) return;
		emit({
			ts_ns: nowNs(),
			src: "ts",
			loc: "console",
			msg: m.type(),
			data: { text },
		});
	});
	page.on("pageerror", (e) => {
		emit({
			ts_ns: nowNs(),
			src: "ts",
			loc: "pageerror",
			level: "error",
			msg: e.name || "Error",
			data: { message: e.message, stack: e.stack },
		});
	});
	page.on("requestfailed", (req) => {
		emit({
			ts_ns: nowNs(),
			src: "net",
			loc: `${req.method()} ${stripBase(req.url())}`,
			level: "error",
			msg: "requestfailed",
			data: { error: req.failure()?.errorText },
		});
	});

	if (INTERCEPT) {
		page.on("request", (req) => {
			const url = req.url();
			if (!url.includes("/api/")) return;
			const start = Date.now();
			req._probeStart = start;
			emit({
				ts_ns: nowNs(),
				src: "net",
				loc: `${req.method()} ${stripBase(url)}`,
				msg: "request",
				data: { post: safePost(req) },
			});
		});
		page.on("response", async (res) => {
			const req = res.request();
			const url = req.url();
			if (!url.includes("/api/")) return;
			let body = null;
			try {
				const text = await res.text();
				body = text.length > 4096 ? text.slice(0, 4096) + "...[truncated]" : text;
			} catch {
				body = "<unreadable>";
			}
			emit({
				ts_ns: nowNs(),
				src: "net",
				loc: `${req.method()} ${stripBase(url)}`,
				msg: "response",
				data: { status: res.status(), body, ms: Date.now() - (req._probeStart ?? Date.now()) },
			});
		});
	}

	let exitCode = 0;
	try {
		// Pre-flight: probe gets shouty if the dashboard isn't up.
		try {
			const res = await ctx.request.get(`${BASE}/healthz`, { timeout: 2000 });
			if (!res.ok()) throw new Error(`healthz ${res.status()}`);
		} catch (e) {
			emit({
				ts_ns: nowNs(),
				src: "probe",
				loc: "preflight",
				level: "error",
				msg: "dashboard not reachable",
				data: { base: BASE, error: e.message },
			});
			exitCode = 3;
			return;
		}

		for (let i = 0; i < steps.length; i++) {
			try {
				await runStep(page, steps[i], i);
			} catch {
				exitCode = 1;
				break;
			}
		}
	} finally {
		// Drain any in-flight TS adapter batch by giving the browser a tick.
		await new Promise((r) => setTimeout(r, 300));
		await browser.close();
		if (OUT) await writeFile(OUT, outChunks.join(""));
		process.exit(exitCode);
	}
}

function stripBase(url) {
	try {
		const u = new URL(url);
		return `${u.pathname}${u.search}`;
	} catch {
		return url;
	}
}

function safePost(req) {
	try {
		const data = req.postData();
		if (!data) return null;
		return data.length > 2048 ? data.slice(0, 2048) + "...[truncated]" : data;
	} catch {
		return null;
	}
}

main().catch((e) => {
	emit({
		ts_ns: nowNs(),
		src: "probe",
		loc: "main",
		level: "error",
		msg: "fatal",
		data: { error: e.message, stack: e.stack },
	});
	process.exit(1);
});
