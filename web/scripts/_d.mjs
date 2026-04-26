import { chromium } from "playwright";
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";

const dataDir = "/tmp/snap-debug-" + Date.now();
mkdirSync(dataDir, { recursive: true });
spawnSync("uv", ["run", "python", "-m", "harness", "--provider", "fake", "--scenario", "perfect", "--runs", "1"], {
	cwd: "/Users/adamsohn/Projects/rubiks-cube-mcp",
	env: { ...process.env, RUBIKS_DATA_DIR: dataDir, VIRTUAL_ENV: "" },
});

const port = 9894;
const server = spawn(
	"uv", ["run", "--package", "dashboard", "uvicorn", "dashboard.app:app", "--port", String(port), "--log-level", "warning"],
	{ cwd: "/Users/adamsohn/Projects/rubiks-cube-mcp", env: { ...process.env, RUBIKS_DATA_DIR: dataDir, VIRTUAL_ENV: "" }, stdio: "ignore" }
);
await new Promise((r) => setTimeout(r, 2000));

// Discover session+run id
const r = await fetch(`http://127.0.0.1:${port}/api/projects/default/sessions`);
const sessions = await r.json();
const sid = sessions[0].session_id;
const r2 = await fetch(`http://127.0.0.1:${port}/api/projects/default/sessions/${sid}/runs`);
const runs = await r2.json();
const rid = runs[0].run_id;
console.log("sid=", sid, "rid=", rid);

const browser = await chromium.launch({ headless: true });
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
page.on("pageerror", (e) => console.log("[err]", e.message, "\n", e.stack));

await page.goto(`http://127.0.0.1:${port}/?project=default&session=${sid}&run=${rid}`, { waitUntil: "networkidle" });
await new Promise((r) => setTimeout(r, 2500));
const txt = await page.evaluate(() => document.body.innerText);
console.log("body text:");
console.log(txt);

await browser.close();
server.kill();
rmSync(dataDir, { recursive: true, force: true });
