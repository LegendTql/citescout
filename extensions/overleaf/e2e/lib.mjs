// Shared helpers for the end-to-end checks. The session cookie and the API token are read from
// files in ~/.config/citescout and are never printed.
import { chromium } from "playwright";
import { mkdtempSync, readFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

export const HERE = dirname(fileURLToPath(import.meta.url));
export const OUT = join(HERE, "out");
export const SERVER = process.env.CITESCOUT_SERVER ?? "http://127.0.0.1:64703";

function secret(file, key) {
  const text = readFileSync(join(homedir(), ".config", "citescout", file), "utf8");
  if (!key) return text.trim();
  const m = new RegExp(`^${key}=(.*)$`, "m").exec(text);
  if (!m) throw new Error(`${key} missing in ${file}`);
  return m[1].trim();
}

export async function launch({ headless = true } = {}) {
  const ext = resolve(HERE, "../dist-e2e");
  const ctx = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), "cs-e2e-")), {
    channel: "chromium", headless, viewport: { width: 1500, height: 950 },
    args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`],
    permissions: ["clipboard-read", "clipboard-write"],
  });
  await ctx.addCookies([{
    name: "overleaf_session2", value: secret("overleaf_test.env", "OVERLEAF_SESSION"),
    domain: ".overleaf.com", path: "/", httpOnly: true, secure: true, sameSite: "Lax",
  }]);
  const sw = ctx.serviceWorkers()[0] ?? await ctx.waitForEvent("serviceworker", { timeout: 15000 });
  const extId = new URL(sw.url()).host;
  return { ctx, sw, extId };
}

export const token = () => secret("serve_token");
export const shot = (page, name) => page.screenshot({ path: join(OUT, name + ".png") });

import AdmZip from "adm-zip";

export function projectUrl() {
  return JSON.parse(readFileSync(join(OUT, "project.json"), "utf8")).url;
}

/** Open the test project and wait for the editor. */
export async function openProject(ctx) {
  const page = await ctx.newPage();
  await page.goto(projectUrl(), { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForSelector(".cm-content", { timeout: 60000 });
  await page.waitForTimeout(2500);
  return page;
}

const row = (page, name) => page.locator(`li[role="treeitem"][aria-label="${name}"]`);

/** Open a file the way a user does: expand the folders on its path, then click its row. */
export async function openFile(page, path) {
  const parts = path.split("/");
  // collapse-insensitive: walk down, expanding what is collapsed. Rows of other papers with the same
  // name are told apart by taking the first row after the parent folder's row.
  let scope = page.locator(".file-tree");
  for (let i = 0; i < parts.length - 1; i++) {
    const f = scope.locator(`li[role="treeitem"][aria-label="${parts[i]}"]`).first();
    if ((await f.getAttribute("aria-expanded")) !== "true") { await f.click(); await page.waitForTimeout(400); }
    scope = f.locator("xpath=following-sibling::ul[1]");
  }
  await scope.locator(`li[role="treeitem"][aria-label="${parts.at(-1)}"]`).first().click();
  await scope.locator(`li[role="treeitem"][aria-label="${parts.at(-1)}"][aria-selected="true"]`).first().waitFor({ timeout: 30000 });
  await page.waitForSelector(".cm-content", { timeout: 30000 });
  await page.waitForTimeout(1500);
}

/** Select the whole source line (= paragraph in the fixture) that contains `text`, like a triple click. */
export async function selectLine(page, text) {
  const line = page.locator(".cm-content .cm-line", { hasText: text }).first();
  await line.scrollIntoViewIfNeeded();
  await line.click({ clickCount: 3 });
  await page.waitForTimeout(700);
}

export const panel = (page) => page.locator("[data-citescout-e2e] .panel");
export const menuButton = (page) => page.locator(".citescout-menu-button");

/** The project's files as Overleaf has them saved (ground truth for every check). */
export async function projectFiles(page) {
  await page.waitForTimeout(2500); // let Overleaf flush the last edits
  const id = projectUrl().split("/").pop();
  // Up to three tries; errors are re-thrown WITHOUT Playwright's call log, which prints the request
  // headers (and so the session cookie).
  let res = null, why = "";
  for (let i = 0; i < 3 && !res; i++) {
    try {
      const r = await page.request.get(`https://www.overleaf.com/project/${id}/download/zip`, { timeout: 120000 });
      if (r.ok()) res = r; else why = "HTTP " + r.status();
    } catch (e) { why = String(e.message ?? e).split("\n")[0]; }
    if (!res) await page.waitForTimeout(5000);
  }
  if (!res) throw new Error("project download failed: " + why);
  const zip = new AdmZip(Buffer.from(await res.body()));
  const out = {};
  for (const e of zip.getEntries()) if (!e.isDirectory) out[e.entryName] = e.getData().toString("utf8");
  return out;
}

/** Wait for a find or scan to finish: a result or an error is in the panel body. */
export async function resultReady(page, ms = 180000) {
  await page.locator("[data-citescout-e2e] .body .cs-find, [data-citescout-e2e] .body .cs-scan, [data-citescout-e2e] .body .cs-error").first().waitFor({ timeout: ms });
  await page.waitForTimeout(400);
}

/** Texts of the toasts currently shown. */
export const toasts = (page) => page.locator("[data-citescout-e2e] .toasts > *").allInnerTexts();

/** Wait until the panel is idle again after Insert (no "working" state), at most `ms`. */
export async function idle(page, ms = 60000) {
  const end = Date.now() + ms;
  await page.waitForTimeout(600);
  while (Date.now() < end) {
    const working = await page.locator("[data-citescout-e2e] .panel.working").count();
    const line = (await page.locator("[data-citescout-e2e] .bibline").innerText().catch(() => "")) ?? "";
    if (!working && !/Opening|Looking|Adding/.test(line)) break;
    await page.waitForTimeout(250);
  }
  await page.waitForTimeout(800);
}

import AdmZipFixture from "adm-zip";
/** The files of the fixture as uploaded. */
export function fixtureFiles() {
  const zip = new AdmZipFixture(join(HERE, "fixtures", "citescout-e2e.zip"));
  const out = {};
  for (const e of zip.getEntries()) if (!e.isDirectory) out[e.entryName] = e.getData().toString("utf8");
  return out;
}

/** Paths whose content differs between two file maps. */
export function changed(a, b) {
  return [...new Set([...Object.keys(a), ...Object.keys(b)])].filter((k) => (a[k] ?? "").trimEnd() !== (b[k] ?? "").trimEnd()).sort();
}

/** Scroll the editor from the top until the source line containing `text` is rendered. */
export async function scrollToLine(page, text) {
  const sc = page.locator(".cm-scroller");
  const line = page.locator(".cm-content .cm-line", { hasText: text });
  await sc.evaluate((el) => { el.scrollTop = 0; });
  await page.waitForTimeout(300);
  for (let i = 0; i < 300 && !(await line.count()); i++) {
    await sc.evaluate((el) => { el.scrollTop += 400; });
    await page.waitForTimeout(120);
  }
  return (await line.count()) > 0;
}

/** Scroll the editor to its very top (the sentence found earlier leaves the rendered lines). */
export async function scrollToTop(page) {
  await page.locator(".cm-scroller").evaluate((el) => { el.scrollTop = 0; });
  await page.waitForTimeout(800);
}
