// Launch headless Chromium with the built extension and report whether its service worker starts.
import { chromium } from "playwright";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
const ext = resolve(process.argv[2] ?? "../dist");
const ctx = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), "cs-e2e-")), {
  channel: "chromium", headless: true,
  args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`],
});
let sw = ctx.serviceWorkers()[0] ?? await ctx.waitForEvent("serviceworker", { timeout: 15000 }).catch(() => null);
console.log("extension service worker:", sw ? sw.url() : "NOT STARTED");
const page = await ctx.newPage();
const r = await page.goto("https://www.overleaf.com/login", { waitUntil: "domcontentloaded", timeout: 45000 });
console.log("overleaf login page:", r?.status(), await page.title());
await ctx.close();
