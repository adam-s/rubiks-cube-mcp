import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto("http://127.0.0.1:8000", { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-testid=shell-timeline], [data-testid=shell-prompts]", { timeout: 8000 });
await page.click("[data-testid=view-toggle-prompts]");
await page.waitForSelector("[data-testid=prompt-list-row]", { timeout: 4000 });
await page.click("[data-testid=prompt-list-row]");
await page.waitForSelector("[data-testid=version-list-header]", { timeout: 4000 });
const r = await page.evaluate(() => ({
  promptListHeaderText: document.querySelector("[data-testid=prompt-list-header]")?.textContent,
  versionListHeaderText: document.querySelector("[data-testid=version-list-header]")?.textContent,
  vdHeaderText: document.querySelector("[data-testid=vd-header]")?.textContent,
  ctas: {
    promptNew: !!document.querySelector("[data-testid=prompt-list-new]"),
    versionNew: !!document.querySelector("[data-testid=version-list-new]"),
    runNew: !!document.querySelector("[data-testid=vd-new-run]"),
  },
}));
console.log(JSON.stringify(r, null, 2));
await page.screenshot({ path: "/tmp/headers-prompts.png" });
await browser.close();
