// Walkthrough 6: checks added after round 10.
import { launch, shot, openProject, openFile, selectLine, menuButton, panel, resultReady, toasts, idle, projectFiles, changed } from "./lib.mjs";
import { configure } from "./setup_ext.mjs";
const P = "[data-citescout-e2e] ";
const log = (...a) => console.log(...a);
const verdict = (ok, label, extra = "") => log(`${ok ? "PASS" : "FAIL"} ${label}${extra ? " — " + extra : ""}`);
const { ctx, extId } = await launch();
await configure(ctx, extId);
const step = async (name, fn) => { try { await fn(); } catch (e) { log(`FAIL ${name} — script error: ${String(e.message ?? e).split("\n")[0].slice(0, 220)}`); } };
const launcherSel = P + 'button[aria-label="CiteScout"]';

await step("project list page", async () => {
  const list = await ctx.newPage();
  await list.goto("https://www.overleaf.com/project", { waitUntil: "domcontentloaded", timeout: 60000 });
  await list.waitForTimeout(4000);
  verdict((await list.locator(launcherSel).count()) === 0 || !(await list.locator(launcherSel).isVisible()), "no round button on the project list page");
  await list.close();
});

const page = await openProject(ctx);
let prev = await projectFiles(page);
async function diff() { const now = await projectFiles(page); const ch = changed(prev, now); prev = now; return { now, ch }; }
async function find(text) { await selectLine(page, text); await menuButton(page).click({ timeout: 10000 }); await resultReady(page); }
const inserts = () => page.locator(P + ".slot-body:visible .cand:not(.done) .primary");
const lineWith = (files, path, word) => (files[path] ?? "").split("\n").find((l) => l.includes(word)) ?? "";

await step("launcher in the editor", async () => {
  await page.waitForTimeout(1500);
  verdict(await page.locator(launcherSel).isVisible(), "the round button is there inside a project");
});

await step("bib selector scope", async () => {
  await openFile(page, "HPCA26/sections/01_introduction.tex"); // HPCA26 and Ppopp26 folders are both expanded now
  await openFile(page, "Ppopp26/sections/01_introduction.tex");
  await find("Many production key-value stores");
  const pills = await page.locator(P + ".bibsel .pill").allInnerTexts();
  verdict(pills.length > 0 && pills.every((p) => p.includes("Ppopp26/")), "the .bib selector lists only this paper's files", JSON.stringify(pills));
});

await step("show more", async () => {
  const more = page.locator(P + ".slot-body:visible button.more");
  if (!(await more.count())) { log("INFO no Show more button in this result:", (await page.locator(P + ".slot-head").allInnerTexts()).map((t) => t.replace(/\n+/g, " / ").slice(0, 60)).join(" ;; ")); return; }
  const vis = async () => { let n = 0; for (const c of await page.locator(P + ".slot-body:visible .cand").all()) if (await c.isVisible()) n++; return n; };
  const before = await vis(); const label = await more.first().innerText();
  await more.first().click(); await page.waitForTimeout(300);
  verdict((await vis()) > before, "Show more reveals hidden suggestions", `${label}: ${before} → ${await vis()} visible`);
});

await step("results survive a reload", async () => {
  const pill = page.locator(P + ".bibsel .pill", { hasText: "refs.bib" }).first();
  if (await pill.count()) { await pill.click(); await page.waitForTimeout(400); }
  const headsBefore = await page.locator(P + ".slot-head").allInnerTexts();
  await page.waitForTimeout(800);
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForSelector(".cm-content", { timeout: 60000 });
  await page.waitForTimeout(3500);
  const launcher = page.locator(launcherSel);
  verdict(await launcher.isVisible(), "after a reload the panel is closed and the round button shows");
  await launcher.click(); await page.waitForTimeout(800);
  const headsAfter = await page.locator(P + ".slot-head").allInnerTexts();
  verdict(headsAfter.length === headsBefore.length && headsAfter.length > 0, "the saved result is back after a reload", `${headsBefore.length} cards before, ${headsAfter.length} after`);
  await shot(page, "w6-restored");
  const first = page.locator(P + ".slot-head").first();
  if ((await first.getAttribute("aria-expanded")) !== "true") { await first.click(); await page.waitForTimeout(300); }
  if (await inserts().count()) {
    await inserts().first().click(); await idle(page, 90000);
    const t = await toasts(page); const d = await diff();
    const key = (/\\cite\{([^},]+)/.exec(lineWith(d.now, "Ppopp26/sections/01_introduction.tex", "key-value stores")) ?? [])[1] ?? "";
    const inBib = key !== "" && (d.now["Ppopp26/refs.bib"] ?? "").includes("{" + key + ",");
    verdict(d.ch.every((c) => c.startsWith("Ppopp26/")) && d.ch.some((c) => c.endsWith("01_introduction.tex")) && inBib, "Insert from a restored result places the cite and the entry is in this paper's .bib", `changed ${JSON.stringify(d.ch)} | key ${key} in Ppopp26/refs.bib: ${inBib} | toasts ${JSON.stringify(t)}`);
  } else log("INFO restored result has no insertable candidate");
});

const end = await projectFiles(page);
const stray = Object.keys(end).filter((k) => k.endsWith(".tex") && /^@\w+\{/m.test(end[k]));
verdict(stray.length === 0, "no BibTeX in any .tex file of the project", JSON.stringify(stray));
await ctx.close();
