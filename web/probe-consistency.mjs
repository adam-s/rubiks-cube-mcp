import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 200 } });

await page.goto("http://127.0.0.1:8000/?workspace=default&view=prompts", { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-testid=top-bar]", { timeout: 8000 });
await page.screenshot({ path: "/tmp/topbar-prompts.png", clip: { x: 0, y: 0, width: 1440, height: 50 } });
const x = await page.evaluate(() =>
    document.querySelector("[data-testid=workspace-switcher]")?.getBoundingClientRect().left
);
console.log("PROMPTS workspace-switcher x:", x);

await page.goto("http://127.0.0.1:8000/?workspace=default&view=timeline", { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-testid=top-bar]", { timeout: 8000 });
await page.screenshot({ path: "/tmp/topbar-timeline.png", clip: { x: 0, y: 0, width: 1440, height: 50 } });
const x2 = await page.evaluate(() =>
    document.querySelector("[data-testid=workspace-switcher]")?.getBoundingClientRect().left
);
console.log("TIMELINE workspace-switcher x:", x2);
await browser.close();
