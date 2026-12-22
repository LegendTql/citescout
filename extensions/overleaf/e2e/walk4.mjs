// Walkthrough 4: more ordinary user behaviour. Each step logs PASS / FAIL / INFO.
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
const step = async (name, fn) => { try { await fn(); } catch (e) { log(`FAIL ${name} — script error: ${String(e.message ?? e).split("\n")[0].slice(0, 200)}`); await shot(page, "w4-error-" + name.replace(/\W+/g, "_")).catch(() => {}); } };

// 1. Really scroll away (mouse wheel), then Insert.
await step("scroll away then insert", async () => {
  const F = "Ppopp26/sections/02_background.tex";
  await openFile(page, F);
  await scrollToLine(page, "Raft was designed");
  await find("Raft was designed");
  await pickBib("refs.bib");
  const line = page.locator(".cm-content .cm-line", { hasText: "Raft was designed" });
  await page.locator(".cm-content").hover({ position: { x: 200, y: 200 } });
  for (let i = 0; i < 60 && (await line.count()); i++) { await page.mouse.wheel(0, -900); await page.waitForTimeout(120); }
  log("INFO sentence rendered after wheel-scrolling up:", await line.count());
  await inserts().first().click();
  await idle(page, 90000);
  const t = await toasts(page);
  const d = await diff();
  verdict(same(d.ch, [F, "Ppopp26/refs.bib"]) && /Raft~\\cite\{/.test(lineWith(d.now, F, "Raft")), "scroll away then insert", `toasts ${JSON.stringify(t)} | ${lineWith(d.now, F, "Raft~").slice(0, 110)}`);
  log("INFO sentence on screen at the end:", await page.locator(".cm-content .cm-line", { hasText: "Raft~" }).count());
});

// 2. A selection of several paragraphs.
await step("several paragraphs", async () => {
  const F = "ATC26/sections/01_introduction.tex";
  await openFile(page, F);
  const first = page.locator(".cm-content .cm-line", { hasText: "Paxos is the classic protocol" }).first();
  const last = page.locator(".cm-content .cm-line", { hasText: "Many production key-value stores" }).first();
  await first.click({ position: { x: 2, y: 5 } });
  await last.click({ modifiers: ["Shift"], clickCount: 1, position: { x: 400, y: 5 } });
  await page.waitForTimeout(700);
  await menuButton(page).click({ timeout: 10000 });
  await resultReady(page);
  const body = (await panel(page).innerText()).replace(/\n+/g, " | ");
  log("INFO result:", body.slice(0, 260));
  verdict(/Selected text \(\d+ sentences\)/.test(body) || /about \d+ sentences/.test(body), "several paragraphs give cards with the passage shown once, or the too-long message", (await heads()).join(" ;; ").slice(0, 300));
  await shot(page, "w4-paragraphs");
});

// 3. More than 12 sentences.
await step("too many sentences", async () => {
  await page.locator(".cm-content").click({ position: { x: 300, y: 100 } });
  await page.keyboard.press("Control+a");
  await page.waitForTimeout(700);
  await menuButton(page).click({ timeout: 10000 });
  await resultReady(page);
  const body = await panel(page).innerText();
  verdict(/Find handles up to/.test(body), "more than 12 sentences gives the plain message", body.replace(/\n+/g, " | ").slice(0, 200));
});

// 4. BibTeX copy, Reject, Show more on a one-sentence find.
await step("bibtex copy and reject", async () => {
  const F = "ATC26/sections/10_related.tex";
  await openFile(page, F);
  await find("Dynamo is a highly available");
  const cands = page.locator(P + ".slot-body:visible .cand");
  const n0 = await cands.count();
  await page.locator(P + ".slot-body:visible .cand .actions button", { hasText: "BibTeX" }).first().click();
  await page.waitForTimeout(600);
  const clip = await page.evaluate(() => navigator.clipboard.readText()).catch((e) => "clipboard unreadable: " + e.message);
  verdict(/^@\w+\{/.test(clip.trim()), "BibTeX button copies an entry", clip.trim().slice(0, 60).replace(/\n/g, " "));
  const more = page.locator(P + ".slot-body:visible button.more");
  log("INFO candidates shown:", n0, "| Show more button:", await more.count() ? (await more.first().innerText()) : "none");
  if (n0 > 0) {
    await page.locator(P + ".slot-body:visible .cand .actions button.reject").first().click();
    await page.waitForTimeout(500);
    verdict((await cands.count()) === n0 - 1, "Reject removes one candidate", `${n0} → ${await cands.count()}`);
  }
  const d = await diff();
  verdict(d.ch.length === 0, "BibTeX copy and Reject change no file", JSON.stringify(d.ch));
});

// 5. The same paper inserted twice into the same sentence.
await step("same paper twice", async () => {
  const F = "ATC26/sections/10_related.tex";
  await find("Dynamo is a highly available"); // a fresh result (the previous step rejected its only candidate)
  await pickBib("refs.bib");
  await inserts().first().click();
  await idle(page, 90000);
  const t1 = await toasts(page);
  let d = await diff();
  const key = (/\\cite\{([^}]+)\}/.exec(lineWith(d.now, F, "Dynamo")) ?? [])[1];
  verdict(same(d.ch, [F, "ATC26/refs.bib"]) && !!key, "first insert", `${JSON.stringify(t1)} key ${key}`);
  await find("Dynamo");
  await pickBib("refs.bib");
  log("INFO second find cards:", (await heads()).join(" ;; ").slice(0, 200));
  if (await inserts().count()) { await inserts().first().click(); await idle(page, 90000); }
  const t2 = await toasts(page);
  d = await diff();
  const bib = d.now["ATC26/refs.bib"];
  const count = (bib.match(new RegExp("\\{" + key + ",", "g")) ?? []).length;
  const line = lineWith(d.now, F, "Dynamo");
  verdict(count === 1 && (line.match(/\\cite\{/g) ?? []).length === 1 && !line.includes(key + "," + key), "same paper twice: one .bib entry, one cite", `toasts ${JSON.stringify(t2)} | entries with key: ${count} | ${line.slice(0, 120)}`);
});

// 6. The user edits the sentence between Find and Insert.
await step("edit between find and insert", async () => {
  const F = "ATC26/sections/01_introduction.tex";
  await openFile(page, F);
  await find("Many production key-value stores");
  await pickBib("refs.bib");
  const line = page.locator(".cm-content .cm-line", { hasText: "Many production key-value stores" }).first();
  await line.click({ position: { x: 3, y: 5 } });
  await page.keyboard.type("Today, ");
  await page.waitForTimeout(600);
  await inserts().first().click();
  await idle(page, 90000);
  const t = await toasts(page);
  const d = await diff();
  const l = lineWith(d.now, F, "key-value stores");
  const cites = (l.match(/\\cite\{/g) ?? []).length;
  const ok = l.startsWith("Today, ") && (cites === 0 ? /copied/.test(t.join(" ")) : /merge trees~\\cite\{/.test(l));
  verdict(ok, "edit between find and insert: placed correctly or safely copied", `toasts ${JSON.stringify(t)} | ${l.slice(0, 150)}`);
  for (const p of Object.keys(d.now).filter((k) => k.endsWith(".tex"))) if (/^@\w+\{/m.test(d.now[p])) log("FAIL BibTeX found in", p);
});

// 7. Minimise, restore, close, reopen.
await step("minimise restore close", async () => {
  const n = await page.locator(P + ".slot-head").count();
  await page.locator(P + '.panel header button[aria-label="Minimise"]').click();
  await page.waitForTimeout(400);
  const hidden = !(await panel(page).isVisible());
  const launcher = page.locator(P + 'button[aria-label="CiteScout"]');
  verdict(hidden && (await launcher.isVisible()), "minimise hides the panel and shows the round button");
  await launcher.click();
  await page.waitForTimeout(400);
  verdict((await panel(page).isVisible()) && (await page.locator(P + ".slot-head").count()) === n, "restore brings the same cards back", `${n} cards`);
  await page.locator(P + '.panel header button[aria-label="Close"]').click();
  await page.waitForTimeout(400);
  await launcher.click();
  await page.waitForTimeout(400);
  verdict((await page.locator(P + ".slot-head").count()) === 0 && /Select text in the editor/.test(await panel(page).innerText()), "close discards, reopening shows the hint");
});

// 8. Reload the page.
await step("reload", async () => {
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForSelector(".cm-content", { timeout: 60000 });
  await page.waitForTimeout(2500);
  const launcher = page.locator(P + 'button[aria-label="CiteScout"]');
  verdict(await launcher.isVisible(), "the round button is back after a reload");
});
const end = await projectFiles(page);
const stray = Object.keys(end).filter((k) => k.endsWith(".tex") && /^@\w+\{/m.test(end[k]));
verdict(stray.length === 0, "no BibTeX in any .tex file of the project", JSON.stringify(stray));
for (const b of Object.keys(end).filter((k) => k.endsWith("refs.bib"))) verdict((end[b].match(/{/g) ?? []).length === (end[b].match(/}/g) ?? []).length, `${b} braces balanced`, `${(end[b].match(/^@/gm) ?? []).length} entries`);
await ctx.close();
