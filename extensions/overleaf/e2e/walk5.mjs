// Walkthrough 5: scroll-back, the same paper twice, two papers at one spot, Show more, Scan and
// Insert from a scan card, a manual file switch during Insert, a slow network, Visual mode.
import { launch, shot, openProject, openFile, selectLine, menuButton, panel, resultReady, toasts, idle, projectFiles, changed, scrollToLine } from "./lib.mjs";
import { configure } from "./setup_ext.mjs";
const P = "[data-citescout-e2e] ";
const log = (...a) => console.log(...a);
const verdict = (ok, label, extra = "") => log(`${ok ? "PASS" : "FAIL"} ${label}${extra ? " — " + extra : ""}`);
const { ctx, extId } = await launch();
await configure(ctx, extId);
const page = await openProject(ctx);
let prev = await projectFiles(page);
async function diff() { const now = await projectFiles(page); const ch = changed(prev, now); prev = now; return { now, ch }; }
const same = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
const lineWith = (files, path, word) => (files[path] ?? "").split("\n").find((l) => l.includes(word)) ?? "";
async function find(text) { await selectLine(page, text); await menuButton(page).click({ timeout: 10000 }); await resultReady(page); }
async function pickBib(name) { const pill = page.locator(P + ".bibsel .pill", { hasText: name }).first(); if (await pill.count()) { await pill.click(); await page.waitForTimeout(400); } }
const inserts = () => page.locator(P + ".slot-body:visible .cand:not(.done) .primary");
const heads = async () => (await page.locator(P + ".slot-head").allInnerTexts()).map((t) => t.replace(/\n+/g, " / ").slice(0, 80));
const openName = () => page.locator('li[role="treeitem"][aria-selected="true"]').getAttribute("aria-label");
const strayBib = (files) => Object.keys(files).filter((k) => k.endsWith(".tex") && /^@\w+\{/m.test(files[k]));
const step = async (name, fn) => { try { await fn(); } catch (e) { log(`FAIL ${name} — script error: ${String(e.message ?? e).split("\n")[0].slice(0, 220)}`); await shot(page, "w5-error-" + name.replace(/\W+/g, "_")).catch(() => {}); } };
const sc = page.locator(".cm-scroller");

await step("scroll back", async () => {
  const F = "ATC26/sections/02_background.tex";
  await openFile(page, F);
  await scrollToLine(page, "Raft was designed");
  await find("Raft was designed");
  await pickBib("refs.bib");
  await sc.evaluate((el) => { el.scrollTop = 0; });
  await page.waitForTimeout(500);
  await page.locator(".cm-content .cm-line").first().click({ position: { x: 3, y: 5 } }); // the cursor leaves the sentence
  await page.waitForTimeout(800);
  const line = page.locator(".cm-content .cm-line", { hasText: "Raft was designed" });
  log("INFO sentence rendered before Insert:", await line.count());
  await inserts().first().click();
  await idle(page, 90000);
  const t = await toasts(page);
  const d = await diff();
  verdict(same(d.ch, [F, "ATC26/refs.bib"]) && /Raft~\\cite\{/.test(lineWith(d.now, F, "Raft")), "Insert scrolls back to a sentence that is off screen", `toasts ${JSON.stringify(t)}`);
  log("INFO cited sentence on screen at the end:", await page.locator(".cm-content .cm-line", { hasText: "Raft~" }).count(), "| open file:", await openName());
});

await step("same paper twice", async () => {
  const F = "ATC26/sections/02_background.tex";
  await scrollToLine(page, "MapReduce popularised");
  await find("MapReduce popularised");
  await pickBib("refs.bib");
  await inserts().first().click();
  await idle(page, 90000);
  let d = await diff();
  const key = (/\\cite\{([^}]+)\}/.exec(lineWith(d.now, F, "MapReduce")) ?? [])[1];
  verdict(!!key && same(d.ch, [F, "ATC26/refs.bib"]), "first insert of the paper", "key " + key);
  await scrollToLine(page, "MapReduce~");
  await find("MapReduce~");
  await pickBib("refs.bib");
  log("INFO cards on the already cited sentence:", (await heads()).join(" ;; ").slice(0, 200), "| body:", (await page.locator(P + ".slot-body:visible").first().innerText().catch(() => "")).replace(/\n+/g, " | ").slice(0, 200));
  if (await inserts().count()) { await inserts().first().click(); await idle(page, 90000); }
  const t = await toasts(page);
  d = await diff();
  const n = ((d.now["ATC26/refs.bib"] ?? prev["ATC26/refs.bib"]).match(new RegExp("\\{" + key + ",", "g")) ?? []).length;
  const l = lineWith(prev, F, "MapReduce");
  verdict(n === 1 && (l.match(new RegExp(key, "g")) ?? []).length === 1, "the same paper a second time adds nothing twice", `toasts ${JSON.stringify(t)} | .bib entries with that key: ${n} | ${l.slice(0, 110)}`);
});

await step("two papers at one spot and show more", async () => {
  const F = "ATC26/sections/10_related.tex";
  await openFile(page, F);
  await sc.evaluate((el) => { el.scrollTop = el.scrollHeight; });
  await page.locator(".cm-content .cm-line").last().click();
  await page.keyboard.press("Control+End");
  await page.keyboard.type("\n\nDistributed consensus protocols have been studied extensively in prior work.\n");
  await page.waitForTimeout(1500);
  await find("Distributed consensus protocols have been studied");
  await pickBib("refs.bib");
  log("INFO cards:", (await heads()).join(" ;; ").slice(0, 200));
  const more = page.locator(P + ".slot-body:visible button.more");
  const vis = async () => { let n = 0; for (const c of await page.locator(P + ".slot-body:visible .cand").all()) if (await c.isVisible()) n++; return n; };
  const shown0 = await vis();
  if (await more.count()) { const label = await more.first().innerText(); await more.first().click(); await page.waitForTimeout(300); verdict((await vis()) > shown0, "Show more reveals further candidates", `${label}: ${shown0} → ${await vis()} visible`); }
  else log("INFO no Show more button (candidates shown:", shown0 + ")");
  if ((await inserts().count()) < 2) { log("INFO fewer than two candidates; merge not tested"); return; }
  await inserts().first().click(); await idle(page, 90000);
  const t1 = await toasts(page);
  await inserts().first().click(); await idle(page, 90000);
  const t2 = await toasts(page);
  const d = await diff();
  const l = lineWith(d.now, F, "Distributed consensus protocols");
  verdict(/\\cite\{[^}]+,[^}]+\}/.test(l) && (l.match(/\\cite\{/g) ?? []).length === 1, "a second paper merges into the same \\cite{}", `${l.slice(0, 160)} | toasts ${JSON.stringify([...t1, ...t2])}`);
  verdict(same(d.ch, [F, "ATC26/refs.bib"]), "only the .tex and the .bib changed", JSON.stringify(d.ch));
  log("INFO card header after two inserts:", (await heads())[0]);
});

await step("scan and insert from a scan card", async () => {
  const F = "Ppopp26/sections/10_related.tex";
  await openFile(page, F);
  const scan = page.locator(P + ".panel header button.scan");
  log("INFO scan button:", await scan.innerText());
  await scan.click();
  await page.waitForTimeout(800);
  const confirm = page.locator(P + ".confirm");
  log("INFO confirmation:", (await confirm.innerText().catch(() => "(none)")).replace(/\n+/g, " | ").slice(0, 260));
  await confirm.locator("button.primary").click();
  const t0 = Date.now();
  await resultReady(page, 600000);
  log("INFO scan took", Math.round((Date.now() - t0) / 1000), "s");
  await shot(page, "w5-scan");
  const text = (await panel(page).innerText()).replace(/\n+/g, " | ");
  log("INFO scan result:", text.slice(0, 500));
  verdict(/Scan of Ppopp26\/sections\/10_related\.tex/i.test(text) && /Scanned as part of Ppopp26\/main\.tex/.test(text), "the scan covers the open file as part of its own paper");
  verdict(!/missing_citation|cite_unsupported|excluding the scanned paper/.test(text), "no internal wording in the scan result");
  const toggle = page.locator(P + ".issue button.toggle").first();
  if (!(await toggle.count())) { log("INFO no card with suggestions"); return; }
  await toggle.click(); await page.waitForTimeout(400);
  await pickBib("refs.bib");
  const head = page.locator(P + ".issue .slot-head").first();
  if ((await head.getAttribute("aria-expanded")) !== "true") { await head.click(); await page.waitForTimeout(300); }
  const ins = page.locator(P + ".issue .slot-body:visible .cand:not(.done) .primary").first();
  if (!(await ins.count())) { log("INFO no insertable candidate in the first card"); return; }
  const sentence = (await page.locator(P + ".issue .issue-sentence").first().innerText()).slice(0, 60);
  await ins.click(); await idle(page, 90000);
  const t = await toasts(page);
  const d = await diff();
  verdict(strayBib(d.now).length === 0 && d.ch.every((c) => c === F || c === "Ppopp26/refs.bib"), "Insert from a scan card changes only that file and its .bib", `changed ${JSON.stringify(d.ch)} | toasts ${JSON.stringify(t)} | sentence: ${sentence}`);
});

await step("manual file switch during insert", async () => {
  const F = "HPCA26/sections/01_introduction.tex";
  await openFile(page, F);
  await find("Paxos is the classic protocol");
  await pickBib("refs.bib");
  await inserts().first().click();
  await page.locator('li[role="treeitem"][aria-label="main.tex"]').last().click({ timeout: 5000 }).catch(() => {}); // the user clicks another file at once
  await idle(page, 90000);
  const t = await toasts(page);
  const d = await diff();
  verdict(strayBib(d.now).length === 0 && d.ch.every((c) => c === F || c === "HPCA26/refs.bib"), "a file switch by the user during Insert damages nothing", `changed ${JSON.stringify(d.ch)} | toasts ${JSON.stringify(t)} | open: ${await openName()}`);
});

await step("visual editor mode", async () => {
  const F = "HPCA26/sections/10_related.tex";
  await openFile(page, F);
  await page.getByText("Visual", { exact: true }).first().click();
  await page.waitForTimeout(2500);
  const line = page.locator(".cm-content .cm-line", { hasText: "Google File System" }).first();
  await line.click({ clickCount: 3 });
  await page.waitForTimeout(800);
  let t = [];
  if (await menuButton(page).count()) {
    await menuButton(page).click(); await resultReady(page);
    await pickBib("refs.bib");
    if (await inserts().count()) { await inserts().first().click(); await idle(page, 60000); t = await toasts(page); }
  } else log("INFO no book button in Visual mode");
  await page.getByText("Code", { exact: true }).first().click();
  await page.waitForTimeout(2000);
  const d = await diff();
  verdict(d.ch.length === 0 && /Code editor/.test(t.join(" ")), "Visual mode: Insert types nothing and says to switch to Code", `changed ${JSON.stringify(d.ch)} | toasts ${JSON.stringify(t)}`);
  if (await inserts().count()) {
    await inserts().first().click(); await idle(page, 90000);
    const d2 = await diff();
    // a Find made in Visual mode places by sentence words: the cite goes to the sentence end (merged into a cite there)
    verdict(/\\cite\{[^}]*ghemawat|Google File System~\\cite\{/.test(lineWith(d2.now, F, "Google File System")) && d2.ch.every((c) => c === F || c === "HPCA26/refs.bib"), "after switching to Code the same Insert works", `changed ${JSON.stringify(d2.ch)} | ${lineWith(d2.now, F, "Google File System").slice(0, 120)}`);
  }
});

const end = await projectFiles(page);
verdict(strayBib(end).length === 0, "no BibTeX in any .tex file of the project", JSON.stringify(strayBib(end)));
for (const b of Object.keys(end).filter((k) => k.endsWith("refs.bib"))) verdict((end[b].match(/{/g) ?? []).length === (end[b].match(/}/g) ?? []).length, `${b} well formed`, `${(end[b].match(/^@/gm) ?? []).length} entries`);
await ctx.close();
