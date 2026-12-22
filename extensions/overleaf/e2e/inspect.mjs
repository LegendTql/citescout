import { launch, shot, OUT } from "./lib.mjs";
import { readFileSync } from "node:fs";
import { join } from "node:path";
const { url } = JSON.parse(readFileSync(join(OUT, "project.json"), "utf8"));
const { ctx } = await launch();
const page = await ctx.newPage();
await page.goto(url, { waitUntil: "domcontentloaded", timeout: 60000 });
await page.waitForSelector(".cm-content", { timeout: 60000 });
await page.waitForTimeout(3000);
const facts = await page.evaluate(() => {
  const sel = document.querySelector('li[role="treeitem"][aria-selected="true"]');
  const strip = (el, n = 600) => el ? el.outerHTML.replace(/\s+/g, " ").slice(0, n) : null;
  const chain = [];
  for (let e = sel; e && chain.length < 9; e = e.parentElement) chain.push(`${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}.${[...e.classList].join(".")}[role=${e.getAttribute("role")}][aria-label=${e.getAttribute("aria-label")}]`);
  const folder = [...document.querySelectorAll('li[role="treeitem"]')].find((l) => l.getAttribute("aria-label") === "Ppopp26");
  return {
    selectedRow: strip(sel, 900),
    ancestorChain: chain,
    folderRow: strip(folder, 700),
    folderNextSibling: folder?.nextElementSibling ? `${folder.nextElementSibling.tagName}.${[...folder.nextElementSibling.classList].join(".")}` : null,
    folderChildUl: folder?.querySelector("ul") ? "ul inside li" : "no ul inside li",
    treeitems: [...document.querySelectorAll('li[role="treeitem"]')].map((l) => `${l.getAttribute("aria-label")}|sel=${l.getAttribute("aria-selected")}|exp=${l.getAttribute("aria-expanded")}|type=${l.querySelector(".entity")?.getAttribute("data-file-type")}`),
    scroller: !!document.querySelector(".cm-scroller"),
    cmEditorParent: (() => { const p = document.querySelector(".cm-editor")?.parentElement; return p ? `${p.tagName}.${[...p.classList].join(".")}` : null; })(),
    tabs: [...document.querySelectorAll('[role="tab"]')].slice(0, 6).map((t) => `${t.textContent?.trim().slice(0, 30)}|sel=${t.getAttribute("aria-selected")}|cls=${[...t.classList].join(".")}`),
    launcherHost: !!document.querySelector("citescout-root, [data-citescout]") || [...document.body.children].filter((c) => c.shadowRoot === null && c.tagName.includes("-")).map((c) => c.tagName),
  };
});
console.log(JSON.stringify(facts, null, 1));
await ctx.close();
