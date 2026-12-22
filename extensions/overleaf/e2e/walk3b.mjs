// Walkthrough 3: what a user does next — a second Insert, Insert after switching files, Insert after
// scrolling away, Insert with a .bib open. After each action the saved files are compared.
import { launch, shot, openProject, openFile, selectLine, menuButton, resultReady, toasts, idle, projectFiles, changed, scrollToLine, scrollToTop } from "./lib.mjs";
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


const BG = "HPCA26/sections/02_background.tex";
// --- C: Find in a long file, scroll far away, then Insert ------------------------------------------
await openFile(page, BG);
log("C sentence reachable by scrolling:", await scrollToLine(page, "Raft was designed"));
const raft = page.locator(".cm-content .cm-line", { hasText: "Raft was designed" });
await find("Raft was designed");
await pickBib("refs.bib");
await scrollToTop(page);
log("C sentence still rendered after scrolling to the top:", await raft.count());
await inserts().first().click();
await idle(page, 90000);
log("C toasts:", await toasts(page));
let r = await check("C insert after scrolling away", [BG, "HPCA26/refs.bib"]);
log("   sentence:", sentenceLine(r.now, BG, "Raft was designed").slice(0, 170));
log("   sentence visible again at the end:", await raft.count());
await shot(page, "w3-C");

// --- D: Find, open the .bib, then Insert -------------------------------------------------------------
await openFile(page, BG);
await scrollToLine(page, "MapReduce popularised");
await find("MapReduce popularised");
await pickBib("refs.bib");
await openFile(page, "HPCA26/refs.bib");
await inserts().first().click();
await idle(page, 90000);
log("D toasts:", await toasts(page), "| open file after:", await openFileName());
r = await check("D insert with the .bib open", [BG, "HPCA26/refs.bib"]);
log("   sentence:", sentenceLine(r.now, BG, "MapReduce").slice(0, 170));
const bib = r.now["HPCA26/refs.bib"];
log("   .bib entries:", (bib.match(/^@/gm) ?? []).length, "| braces balanced:", (bib.match(/{/g) ?? []).length === (bib.match(/}/g) ?? []).length);
for (const p of ["HPCA26/sections/01_introduction.tex", "HPCA26/sections/10_related.tex", BG]) log("   stray BibTeX in", p + ":", /^@\w+\{/m.test(r.now[p]));
await shot(page, "w3-D");
await ctx.close();
