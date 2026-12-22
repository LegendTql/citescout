// Walkthrough 1: configure the extension, open a section file, select a sentence, press the book button.
import { launch, shot, openProject, openFile, selectLine, panel, menuButton } from "./lib.mjs";
import { configure } from "./setup_ext.mjs";
const { ctx, extId } = await launch();
console.log("options:", await configure(ctx, extId));
const page = await openProject(ctx);
page.on("console", (m) => { if (m.type() === "error") console.log("page error:", m.text().slice(0, 160)); });
await openFile(page, "Ppopp26/sections/01_introduction.tex");
await shot(page, "w1-file-open");
await selectLine(page, "Paxos is the classic protocol");
await shot(page, "w1-selected");
console.log("book button in Overleaf's menu:", await menuButton(page).count());
await menuButton(page).click({ timeout: 10000 });
await panel(page).waitFor({ timeout: 15000 });
await page.waitForFunction(() => {
  const r = document.querySelector("[data-citescout-e2e]")?.shadowRoot;
  return r && (r.querySelector(".slot-card, .cs-error") || /not reachable|token|error/i.test(r.textContent ?? ""));
}, null, { timeout: 120000 }).catch(() => console.log("no result within 120 s"));
await page.waitForTimeout(1000);
await shot(page, "w1-result");
console.log("panel text:", (await panel(page).innerText()).replace(/\n+/g, " | ").slice(0, 700));
await ctx.close();
