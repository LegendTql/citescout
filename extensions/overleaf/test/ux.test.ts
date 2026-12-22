// @vitest-environment jsdom
import { test, expect, vi } from "vitest";
import { activeFileName, rangeText } from "../src/core/editor";
import { ensureMenuButton, fabNeeded, menuPresent, watchMenu } from "../src/core/menu";
import { addToBib, bibRows, chooseBibFor, keyOfBibtex } from "../src/core/bibfile";
import { scanCost, scanLabel } from "../src/core/text";
import { handle } from "../src/core/protocol";
import { createPrefs, type StorageLike } from "../src/core/prefs";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));

// ---- A. menu ----------------------------------------------------------------

const MENU = `<div class="editor-floating-menu editor-floating-menu-visible">
  <button class="editor-floating-menu-button" aria-label="Add comment"><svg/></button>
  <div class="editor-floating-menu-divider"></div>
  <button class="editor-floating-menu-button" aria-label="Writing tools"><svg/></button></div>`;

test("menu button is added once, after a divider, with Overleaf's own class", () => {
  document.body.innerHTML = MENU;
  const act = vi.fn();
  expect(ensureMenuButton(document, act)).toBe(1);
  expect(ensureMenuButton(document, act)).toBe(0);
  const menu = document.querySelector(".editor-floating-menu")!;
  const btn = menu.querySelector<HTMLButtonElement>("button.citescout-menu-button")!;
  expect(menu.querySelectorAll(".citescout-menu-button")).toHaveLength(1);
  expect(btn.className).toBe("editor-floating-menu-button citescout-menu-button");
  expect(btn.getAttribute("aria-label")).toBe("Find citations (CiteScout)");
  expect(btn.hasAttribute("title")).toBe(false);
  expect(btn.type).toBe("button");
  expect(btn.previousElementSibling!.className).toBe("editor-floating-menu-divider");
  const svg = btn.querySelector("svg")!;
  expect(svg.getAttribute("width")).toBe("24");
  expect(svg.getAttribute("height")).toBe("24");
  expect(svg.getAttribute("fill")).toBe("currentColor");
  expect(svg.getAttribute("aria-hidden")).toBe("true");
  expect(btn.getAttribute("style")).toBeNull();
  // Overleaf's own nodes are untouched
  expect(menu.children).toHaveLength(5);
  expect(menu.children[0]!.getAttribute("aria-label")).toBe("Add comment");
});

test("menu button is re-added when Overleaf replaces the menu node", async () => {
  document.body.innerHTML = MENU;
  const obs = watchMenu(document, vi.fn());
  expect(document.querySelectorAll(".citescout-menu-button")).toHaveLength(1);
  document.querySelector(".editor-floating-menu")!.remove();
  document.body.insertAdjacentHTML("beforeend", MENU);
  await tick(5);
  expect(document.querySelectorAll(".citescout-menu-button")).toHaveLength(1);
  expect(document.querySelector(".editor-floating-menu .citescout-menu-button")).not.toBeNull();
  obs.disconnect();
});

test("menu button acts on mousedown (default prevented, not propagated); click does nothing", () => {
  document.body.innerHTML = MENU;
  const act = vi.fn();
  ensureMenuButton(document, act);
  const outer = vi.fn();
  document.querySelector(".editor-floating-menu")!.addEventListener("mousedown", outer);
  const btn = document.querySelector(".citescout-menu-button")!;
  const down = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
  btn.dispatchEvent(down);
  expect(down.defaultPrevented).toBe(true);
  expect(outer).not.toHaveBeenCalled();
  expect(act).toHaveBeenCalledTimes(1);
  btn.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
  expect(act).toHaveBeenCalledTimes(1);
});

test("the fallback pill is needed only with a selection and no Overleaf menu", () => {
  document.body.innerHTML = `<div class="cm-content" contenteditable="true"><div class="cm-line">Some words here.</div></div>`;
  const t = document.querySelector(".cm-line")!.firstChild!;
  const r = document.createRange(); r.setStart(t, 0); r.setEnd(t, 4);
  document.getSelection()!.removeAllRanges(); document.getSelection()!.addRange(r);
  expect(menuPresent(document)).toBe(false);
  expect(fabNeeded(document)).toBe(true);
  document.body.insertAdjacentHTML("beforeend", MENU);
  expect(menuPresent(document)).toBe(true);
  expect(fabNeeded(document)).toBe(false);
});

// ---- B.1 placement: see place.test.ts (find-by-text; no saved Range, no caret) ----

function editor(lines: string[]) {
  document.body.innerHTML =
    `<div class="cm-content" contenteditable="true">${lines.map((l) => `<div class="cm-line">${l}</div>`).join("")}</div>`;
  return Array.from(document.querySelectorAll(".cm-line"));
}
function selectAll(from: Node, a: number, to: Node, b: number): Range {
  const r = document.createRange(); r.setStart(from, a); r.setEnd(to, b);
  document.getSelection()!.removeAllRanges(); document.getSelection()!.addRange(r);
  return r;
}

// ---- B.2 .bib ----------------------------------------------------------------

const rowHtml = (name: string, sel = false) =>
  `<li role="treeitem" aria-label="${name}" ${sel ? 'aria-selected="true" class="selected"' : 'aria-selected="false"'}>` +
  `<div class="entity" data-file-id="${name}" data-file-type="${name.includes(".") ? "doc" : "folder"}"><div class="entity-name"><div class="item-name"><span>${name}</span></div></div></div></li>`;

test("activeFileName reads the selected treeitem's aria-label, then .item-name", () => {
  document.body.innerHTML = `<ul>${rowHtml("main.tex", true)}${rowHtml("refs.bib")}</ul>`;
  expect(activeFileName(document)).toBe("main.tex");
  document.body.innerHTML = `<ul><li role="treeitem" aria-selected="true"><div class="item-name"><span>sec/a.tex</span></div></li></ul>`;
  expect(activeFileName(document)).toBe("sec/a.tex");
  document.body.innerHTML = `<ul>${rowHtml("main.tex")}</ul>`;
  expect(activeFileName(document)).toBeNull();
});

test("bibRows lists .bib treeitems by aria-label", () => {
  document.body.innerHTML = `<ul>${rowHtml("main.tex", true)}${rowHtml("refs.bib")}${rowHtml("Other.BIB")}${rowHtml("x.bibx")}</ul>`;
  expect(bibRows(document).map((r) => r.name)).toEqual(["refs.bib", "Other.BIB"]);
});

test("chooseBibFor at the project root: one .bib is used; several need the user's pick (nothing preselected); none", () => {
  const r = (n: string) => ({ name: n, path: n });
  const rows = [r("a.bib"), r("b.bib")];
  expect(chooseBibFor([r("only.bib")], "main.tex", null)).toEqual({ kind: "use", path: "only.bib" });
  expect(chooseBibFor([r("only.bib")], "main.tex", "gone.bib")).toEqual({ kind: "use", path: "only.bib" });
  expect(chooseBibFor(rows, "main.tex", "b.bib")).toEqual({ kind: "use", path: "b.bib" });
  expect(chooseBibFor(rows, "main.tex", null)).toEqual({ kind: "ask", paths: ["a.bib", "b.bib"] });
  expect(chooseBibFor(rows, "main.tex", "gone.bib")).toEqual({ kind: "ask", paths: ["a.bib", "b.bib"] });
  expect(chooseBibFor([], "main.tex", "a.bib")).toEqual({ kind: "none" });
});

test("keyOfBibtex", () => {
  expect(keyOfBibtex("@article{vaswani17,\n title={x}}")).toBe("vaswani17");
  expect(keyOfBibtex("junk")).toBeNull();
});

interface FakeOpts {
  bibText?: string; clickWorks?: boolean; execWorks?: boolean;
  keydownWorks?: boolean; gap?: boolean; flicker?: boolean; wrongBack?: boolean; rerender?: boolean;
  folderSelected?: boolean;
  /** back on main.tex the rendered lines differ from before (scrolled / other part) */ backScrolled?: boolean;
  /** the row says main.tex but the editor still shows the .bib text */ backShowsBib?: boolean;
}

let offClick: (() => void) | undefined;
/** A fake Overleaf: clicking a row selects it and swaps the editor text; Ctrl+End moves the caret to the end. */
function fakeOverleaf(opts: FakeOpts = {}) {
  const files: Record<string, string[]> = {
    "main.tex": ["\\section{Intro}", "Raft works."],
    "refs.bib": (opts.bibText ?? "@article{old,\n  title={Old}\n}").split("\n"),
  };
  const tree = () => `<ul>${opts.folderSelected ? rowHtml("figs", true) : ""}${rowHtml("main.tex", !opts.folderSelected)}${rowHtml("refs.bib")}</ul>`;
  document.body.innerHTML = tree() + `<div class="cm-content" contenteditable="true"></div>`;
  const content = document.querySelector<HTMLElement>(".cm-content")!;
  const mk = (l: string) => Object.assign(document.createElement("div"), { className: "cm-line", textContent: l });
  const show = (name: string, text?: string[]) => {
    content.replaceChildren(...(text ?? files[name]!).map(mk));
    if (opts.gap) content.append(Object.assign(document.createElement("div"), { className: "cm-gap" }));
  };
  show("main.tex");
  let open = "main.tex";
  const events: string[] = [];
  let flick: ReturnType<typeof setInterval> | undefined;
  const select = (name: string) => {
    document.querySelectorAll("li").forEach((x) => { x.setAttribute("aria-selected", "false"); x.classList.remove("selected"); });
    const li = document.querySelector(`li[aria-label="${name}"]`)!;
    li.setAttribute("aria-selected", "true"); li.classList.add("selected");
    open = name;
    show(name, opts.wrongBack && name === "main.tex" ? ["LOADING"]
      : opts.backScrolled && name === "main.tex" ? ["Raft works.", "Later line.", "And another."]
      : opts.backShowsBib && name === "main.tex" ? files["refs.bib"] : undefined);
    if (opts.flicker && name === "refs.bib") {
      let n = 0;
      flick = setInterval(() => { content.firstElementChild!.textContent = "tick " + n++; }, 10);
    }
    if (opts.rerender) {
      const sel = name;
      document.querySelector("ul")!.outerHTML = tree().replace(/aria-selected="true"/g, 'aria-selected="false"').replace(`aria-label="${sel}" aria-selected="false"`, `aria-label="${sel}" aria-selected="true"`);
    }
  };
  offClick?.(); // listeners of earlier fakes must not react to this one
  const onClick = (e: Event) => {
    const li = (e.target as Element).closest("li");
    if (!li) return;
    const name = li.getAttribute("aria-label")!;
    events.push("click " + name);
    if (opts.clickWorks !== false && !opts.folderSelected) setTimeout(() => select(name), 20);
  };
  document.body.addEventListener("click", onClick);
  offClick = () => document.body.removeEventListener("click", onClick);
  content.addEventListener("keydown", (e) => {
    const k = e as KeyboardEvent;
    events.push(`keydown ${k.key} ctrl=${k.ctrlKey} meta=${k.metaKey}`);
    if (k.key === "End" && (k.ctrlKey || k.metaKey) && opts.keydownWorks !== false) {
      const last = content.querySelectorAll(".cm-line");
      const r = document.createRange();
      r.selectNodeContents(last[last.length - 1]!); r.collapse(false);
      document.getSelection()!.removeAllRanges(); document.getSelection()!.addRange(r);
    }
  });
  const inserted: string[] = [];
  (document as any).execCommand = vi.fn((_c: string, _u: boolean, text: string) => {
    if (opts.execWorks === false) return false;
    inserted.push(text);
    const gap = content.querySelector(".cm-gap");
    for (const l of text.split("\n")) content.insertBefore(mk(l), gap);
    files[open] = Array.from(content.querySelectorAll(".cm-line")).map((x) => x.textContent!);
    return true;
  });
  const sel = () => activeFileName(document);
  return { files, events, inserted, sel, content, open: () => open, stop: () => clearInterval(flick) };
}

const FAST = { timeoutMs: 400, pollMs: 5, stableMs: 20, emptyMs: 60 };
const BIBTEX = "@article{new1,\n  title={New}\n}";

test("addToBib opens the .bib, goes to the end, appends, switches back", async () => {
  const f = fakeOverleaf();
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r).toEqual({ status: "added", restored: true });
  expect(f.events[0]).toBe("click refs.bib");
  expect(f.events).toContain("keydown End ctrl=true meta=false");
  expect(f.inserted).toEqual(["\n\n" + BIBTEX + "\n"]);
  expect(f.files["refs.bib"]!.join("\n")).toContain("{new1,");
  expect(f.events.at(-1)).toBe("click main.tex");
  expect(f.sel()).toBe("main.tex");
});

test("addToBib skips when the key is already in the file, and still switches back", async () => {
  const f = fakeOverleaf({ bibText: "@article{new1,\n  title={Have}\n}" });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r).toEqual({ status: "skipped", restored: true });
  expect(f.inserted).toEqual([]);
  expect(f.sel()).toBe("main.tex");
});

test("no .entity fallback: when the row click does not open the file, no mousedown/mouseup/click is sent to .entity", async () => {
  fakeOverleaf({ clickWorks: false });
  const seen: string[] = [];
  const ent = document.querySelector('li[aria-label="refs.bib"] .entity')!;
  for (const t of ["mousedown", "mouseup", "click"]) ent.addEventListener(t, () => seen.push(t));
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, { ...FAST, timeoutMs: 300 });
  expect(r.status).toBe("open-timeout");
  expect(seen).toEqual([]); // the one click goes to the row, none to .entity
});

test("addToBib reports open-timeout when the file never opens", async () => {
  const f = fakeOverleaf({ clickWorks: false });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, { ...FAST, timeoutMs: 120 });
  expect(r.status).toBe("open-timeout");
  expect(f.inserted).toEqual([]);
  expect(f.sel()).toBe("main.tex");
});

test("addToBib reports append-failed when the editor refuses the text, and switches back", async () => {
  const f = fakeOverleaf({ execWorks: false });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r).toEqual({ status: "append-failed", restored: true });
  expect(f.sel()).toBe("main.tex");
});

test("addToBib uses Cmd+End on macOS", async () => {
  const f = fakeOverleaf();
  await addToBib(document, "refs.bib", "new1", BIBTEX, { ...FAST, mac: true });
  expect(f.events).toContain("keydown End ctrl=false meta=true");
});

test("addToBib with no such row fails without touching anything", async () => {
  const f = fakeOverleaf();
  const r = await addToBib(document, "nope.bib", "k", BIBTEX, FAST);
  expect(r.status).toBe("open-failed");
  expect(f.events).toEqual([]);
});

// ---- misc: prefs, options, scan -------------------------------------------------

function memStorage(init: Record<string, unknown> = {}): StorageLike {
  const m: Record<string, unknown> = { ...init };
  return {
    get: async (keys: string[]) => Object.fromEntries(keys.filter((k) => k in m).map((k) => [k, m[k]])),
    set: async (o: Record<string, unknown>) => { Object.assign(m, o); },
  };
}

test("prefs: per-project choice round-trips; choices of earlier builds (old key) are ignored", async () => {
  const p = createPrefs(memStorage({ bibChoices: { P1: "sample-base.bib" }, defaultBib: "software.bib" }));
  expect(await p.get("P1")).toEqual({ remembered: null });
  await p.set("P1", "my.bib");
  await p.set("P2", "other.bib");
  expect(await p.get("P1")).toEqual({ remembered: "my.bib" });
  expect(await p.get("P2")).toEqual({ remembered: "other.bib" });
  expect(await p.get(null)).toEqual({ remembered: null });
});

test("handle(bibprefs / setbib) go through the prefs store", async () => {
  const prefs = createPrefs(memStorage());
  const d: any = { client: {}, fetchZip: async () => new ArrayBuffer(0), baseUrl: "http://127.0.0.1:1", prefs };
  expect(await handle({ type: "setbib", projectId: "P1", name: "a.bib" }, d)).toEqual({ ok: true, data: null });
  expect(await handle({ type: "bibprefs", projectId: "P1" }, d)).toEqual({ ok: true, data: { remembered: "a.bib" } });
});

test("scan: the request carries `only` (a project path is passed through)", async () => {
  const startScan = vi.fn(async () => "J");
  const d: any = {
    client: { uploadProject: async () => ({ project_id: "P1" }), startScan },
    fetchZip: async () => new ArrayBuffer(0), baseUrl: "http://127.0.0.1:1",
  };
  await handle({ type: "scan", projectId: "aaaaaaaaaaaaaaaaaaaaaaaa", maxClaims: 3, maxAudit: 4, only: "A/intro.tex" }, d);
  expect(startScan).toHaveBeenLastCalledWith({ paper: "overleaf:aaaaaaaaaaaaaaaaaaaaaaaa", project_id: "P1", max_claims: 3, max_audit: 4, only: "A/intro.tex" });
  const h = { per_claim_usd: 0.05, per_audit_usd: 0.01 } as any;
  expect(scanCost(h, 20, 50).toFixed(2)).toBe("1.50");
});

test("the server's 400 message for an unknown file reaches the user", async () => {
  const { ApiError } = await import("@citescout/shared");
  const d: any = {
    client: { uploadProject: async () => ({ project_id: "P1" }),
      startScan: async () => { throw new ApiError("bad_request", "'x.tex' is not a .tex file of the project; the project's .tex files: main.tex", 400); } },
    fetchZip: async () => new ArrayBuffer(0), baseUrl: "http://127.0.0.1:1",
  };
  const r = await handle({ type: "scan", projectId: "aaaaaaaaaaaaaaaaaaaaaaaa", maxClaims: 1, maxAudit: 1, only: "x.tex" }, d);
  expect(r.ok).toBe(false);
  expect((r as any).message).toContain("main.tex");
});

// ---- fix round 1: failure paths of the .bib edit -----------------------------------

import { caretAtDocEnd } from "../src/core/bibfile";
import { createGate } from "../src/core/gate";

test("caret not at the end (a .cm-gap follows): nothing is inserted, status end-failed, file switched back", async () => {
  const f = fakeOverleaf({ gap: true });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r).toEqual({ status: "end-failed", restored: true });
  expect(f.inserted).toEqual([]);
  expect(f.sel()).toBe("main.tex");
});

test("Ctrl+End ignored by the editor: the caret is placed at the end of the last line and re-checked", async () => {
  const f = fakeOverleaf({ keydownWorks: false });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r.status).toBe("added");
  expect(f.inserted).toHaveLength(1);
});

test("caretAtDocEnd: needs a collapsed caret at the end of the last rendered line", () => {
  editor(["one", "two"]);
  const lines = document.querySelectorAll(".cm-line");
  selectAll(lines[1]!.firstChild!, 3, lines[1]!.firstChild!, 3);
  expect(caretAtDocEnd(document)).toBe(true);
  selectAll(lines[1]!.firstChild!, 1, lines[1]!.firstChild!, 1);
  expect(caretAtDocEnd(document)).toBe(false); // middle of the last line
  selectAll(lines[0]!.firstChild!, 3, lines[0]!.firstChild!, 3);
  expect(caretAtDocEnd(document)).toBe(false); // not the last line
  selectAll(lines[1]!.firstChild!, 0, lines[1]!.firstChild!, 3);
  expect(caretAtDocEnd(document)).toBe(false); // not collapsed
});

test("insert that the editor accepts but that does not show up at the end is not reported as added", async () => {
  const f = fakeOverleaf();
  (document as any).execCommand = vi.fn(() => true); // claims success, changes nothing
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r.status).toBe("append-failed");
  expect(f.sel()).toBe("main.tex");
});

test("a selected folder row is not 'the open file': nothing is clicked or edited", async () => {
  const f = fakeOverleaf({ folderSelected: true });
  expect(activeFileName(document)).toBeNull();
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r.status).toBe("open-failed");
  expect(f.events).toEqual([]);
  expect(f.inserted).toEqual([]);
});

test("unstable content after the click (still changing): the .bib is not edited", async () => {
  const f = fakeOverleaf({ flicker: true });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, { ...FAST, timeoutMs: 250 });
  f.stop();
  expect(r.status).toBe("open-timeout");
  expect(f.inserted).toEqual([]);
});

test("an empty .bib counts as open only after staying empty; the entry is then added", async () => {
  const f = fakeOverleaf({ bibText: "" });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r.status).toBe("added");
  expect(f.sel()).toBe("main.tex");
});

test("back on the original file with other rendered lines than before (scrolled) -> restored, no message", async () => {
  const f = fakeOverleaf({ backScrolled: true });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r).toEqual({ status: "added", restored: true });
  expect(f.sel()).toBe("main.tex");
  const r2 = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST); // the skip path too
  expect(r2).toEqual({ status: "skipped", restored: true });
});

test("switch back: the row says main.tex but the editor still shows the .bib text -> restored false, stillOn named", async () => {
  fakeOverleaf({ backShowsBib: true });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, { ...FAST, timeoutMs: 200 });
  expect(r.status).toBe("added");
  expect(r.restored).toBe(false);
  expect(r.stillOn).toBe("main.tex");
});

test("rows re-rendered by Overleaf after a click (stale elements) are found again by name", async () => {
  const f = fakeOverleaf({ rerender: true });
  const r = await addToBib(document, "refs.bib", "new1", BIBTEX, FAST);
  expect(r).toEqual({ status: "added", restored: true });
  expect(f.sel()).toBe("main.tex");
});

test("a folder row is not a .bib row, and isn't selected as the open file", () => {
  document.body.innerHTML = `<ul>${rowHtml("figs", true)}${rowHtml("x.tex")}</ul>`;
  expect(activeFileName(document)).toBeNull();
});

test("the gate: a double click runs the action once; busy flips synchronously and is cleared after errors", async () => {
  const changes: boolean[] = [];
  const g = createGate((b) => changes.push(b));
  let runs = 0;
  const act = async () => { runs++; await tick(5); return "ok"; };
  const a = g.run(act);
  expect(g.busy).toBe(true);
  const b = g.run(act);
  expect(await a).toBe("ok");
  expect(await b).toBeUndefined();
  expect(runs).toBe(1);
  expect(g.busy).toBe(false);
  await expect(g.run(async () => { throw new Error("x"); })).rejects.toThrow("x");
  expect(g.busy).toBe(false);
  expect(changes).toEqual([true, false, true, false]);
});

test("the service worker rejects malformed bibprefs / setbib messages", async () => {
  const prefs = createPrefs(memStorage());
  const d: any = { client: {}, fetchZip: async () => new ArrayBuffer(0), baseUrl: "http://127.0.0.1:1", prefs };
  const bad = [
    { type: "setbib", projectId: "", name: "a.bib" },
    { type: "setbib", projectId: "P", name: "a.txt" },
    { type: "setbib", projectId: "P", name: "../a.bib" },
    { type: "setbib", projectId: "P", name: "dir//a.bib" },
    { type: "setbib", projectId: "P", name: "a.bib", scope: "x/y" },
    { type: "setbib", projectId: "P", name: "dir\\a.bib" },
    { type: "setbib", projectId: "P", name: ".bib" },
    { type: "setbib", projectId: "P".repeat(101), name: "a.bib" },
    { type: "setbib", projectId: 5, name: "a.bib" },
    { type: "setbib", projectId: "P", name: "a".repeat(510) + ".bib" },
    { type: "bibprefs", projectId: "" },
    { type: "bibprefs", projectId: 7 },
  ];
  for (const m of bad) expect((await handle(m as any, d)).ok, JSON.stringify(m)).toBe(false);
  expect((await handle({ type: "setbib", projectId: "P", name: "refs.bib" }, d)).ok).toBe(true);
  expect((await handle({ type: "setbib", projectId: "P", name: "dir/a.bib", scope: "dir" }, d)).ok).toBe(true); // paths are allowed now
  expect((await handle({ type: "bibprefs", projectId: null }, d)).ok).toBe(true);
  expect(await prefs.get("P")).toEqual({ remembered: "refs.bib" });
});

test("scanLabel names the open .tex file", () => {
  expect(scanLabel("abstract.tex")).toEqual({
    text: "Scan abstract.tex",
    title: "Check abstract.tex for missing and unsupported citations.",
    disabled: false,
  });
});

test("scanLabel is disabled without a .tex file", () => {
  for (const f of [null, "refs.bib", "acmart.cls"]) {
    const l = scanLabel(f);
    expect(l.disabled).toBe(true);
    expect(l.text).toBe("Scan: open a .tex file");
  }
});

test("scanLabel cuts a long name in the middle and keeps the full name in the tooltip", () => {
  const name = "a-very-long-section-name-for-the-evaluation.tex";
  const l = scanLabel(name);
  expect(l.text.length).toBe("Scan ".length + 22);
  expect(l.text).toContain("\u2026");
  expect(l.text.endsWith(".tex")).toBe(true);
  expect(l.title).toContain(name);
});
