import { chromium } from "playwright";

const BASE = process.env.BASE ?? "http://localhost:5173";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
page.on("console", (msg) => { if (msg.type() === "error") errors.push(`console: ${msg.text()}`); });

await page.goto(BASE, { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-testid=shell-timeline], [data-testid=shell-prompts]", { timeout: 8000 });

const timelineShape = await page.evaluate(() => ({
	mode: document.querySelector("[data-testid=shell-prompts]") ? "prompts" : (document.querySelector("[data-testid=shell-timeline]") ? "timeline" : "?"),
	hasSidebar: !!document.querySelector("aside.dash-sidebar, .dash-sidebar"),
	hasInspector: !!document.querySelector(".dash-inspector"),
	hasViewToggleInTopbar: !!document.querySelector("[data-testid=topbar-view-toggle-slot]"),
	hasLaunchInTopbar: !!document.querySelector("[data-testid=topbar-launch-slot]"),
	togglePromptsSelector: !!document.querySelector("[data-testid=view-toggle-prompts]"),
}));
console.log("TIMELINE:", JSON.stringify(timelineShape));
await page.screenshot({ path: "/tmp/shell-timeline.png", fullPage: false });

// Toggle to prompts via the topbar tab
await page.click("[data-testid=view-toggle-prompts]");
await page.waitForSelector("[data-testid=shell-prompts]", { timeout: 4000 });

const promptsShape = await page.evaluate(() => ({
	mode: document.querySelector("[data-testid=shell-prompts]") ? "prompts" : (document.querySelector("[data-testid=shell-timeline]") ? "timeline" : "?"),
	hasSidebar: !!document.querySelector("aside.dash-sidebar, .dash-sidebar"),
	hasInspector: !!document.querySelector(".dash-inspector"),
	hasSearchBar: !!document.querySelector("[data-testid=prompt-search-bar]"),
	hasQuickAll: !!document.querySelector("[data-testid=quick-all]"),
	hasLaunchInTopbar: !!document.querySelector("[data-testid=topbar-launch-slot]"),
}));
console.log("PROMPTS:", JSON.stringify(promptsShape));
await page.screenshot({ path: "/tmp/shell-prompts.png", fullPage: false });

if (errors.length) console.log("ERRORS:", errors.slice(0, 10));
await browser.close();
