// Walkthrough 3: what a user does next — a second Insert, Insert after switching files, Insert after
// scrolling away, Insert with a .bib open. After each action the saved files are compared.
import { launch, shot, openProject, openFile, selectLine, menuButton, resultReady, toasts, idle, projectFiles, changed } from "./lib.mjs";
import { configure } from "./setup_ext.mjs";
const P = "[data-citescout-e2e] ";
const log = (...a) => console.log(...a);
const { ctx, extId } = await launch();
await configure(ctx, extId);
const page = await openProject(ctx);
let prev = await projectFiles(page);
async function check(label, expectFiles) {
  const now = await projectFiles(page);
  const ch = changed(prev, now);
  const ok = JSON.stringify(ch) === JSON.stringify([...expectFiles].sort());
  log(`${ok ? "PASS" : "FAIL"} ${label}: changed ${JSON.stringify(ch)}${ok ? "" : " expected " + JSON.stringify([...expectFiles].sort())}`);
  const out = { now, ch };
  prev = now;
  return out;
}
const openFileName = () => page.locator('li[role="treeitem"][aria-selected="true"]').getAttribute("aria-label");
async function find(text) {
  await selectLine(page, text);
  await menuButton(page).click({ timeout: 10000 });
  await resultReady(page);
}
async function pickBib(name) {
  const pill = page.locator(P + ".bibsel .pill", { hasText: name }).first();
  if (await pill.count()) { await pill.click(); await page.waitForTimeout(400); }
}
const inserts = () => page.locator(P + ".slot-body:visible .cand:not(.done) .primary");
const sentenceLine = (files, path, word) => (files[path] ?? "").split("\n").find((l) => l.includes(word)) ?? "";

// --- A: two Inserts into the same spot -------------------------------------------------------
const INTRO = "HPCA26/sections/01_introduction.tex";
await openFile(page, INTRO);
await find("Many production key-value stores");
log("A cards:", (await page.locator(P + ".slot-head").allInnerTexts()).map((t) => t.replace(/\n+/g, " / ").slice(0, 70)));
await pickBib("refs.bib");
await inserts().first().click();
await idle(page);
log("A1 toasts:", await toasts(page));
let r = await check("A1 first insert", [INTRO, "HPCA26/refs.bib"]);
log("   sentence:", sentenceLine(r.now, INTRO, "key-value stores").slice(0, 170));
if (await inserts().count()) {
  await inserts().first().click();
  await idle(page);
  log("A2 toasts:", await toasts(page));
  r = await check("A2 second insert, same card", [INTRO, "HPCA26/refs.bib"]);
  log("   sentence:", sentenceLine(r.now, INTRO, "key-value stores").slice(0, 200));
} else log("A2 skipped: the open card has no second candidate");
await shot(page, "w3-A");

// --- B: Find, switch to another file, then Insert ------------------------------------------------
const REL = "HPCA26/sections/10_related.tex";
await openFile(page, REL);
await find("Dynamo is a highly available");
await pickBib("refs.bib");
await openFile(page, "HPCA26/main.tex");
log("B on file before insert:", await openFileName());
await inserts().first().click();
await idle(page, 90000);
log("B toasts:", await toasts(page), "| open file after:", await openFileName());
r = await check("B insert after switching files", [REL, "HPCA26/refs.bib"]);
log("   sentence:", sentenceLine(r.now, REL, "Dynamo").slice(0, 170));
await shot(page, "w3-B");

await ctx.close();
