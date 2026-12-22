// @vitest-environment jsdom
import { test, expect, vi, beforeEach } from "vitest";
import { activeFilePath, activeFileName } from "../src/core/editor";
import { addToBib, bibRows, bibLabels, chooseBibFor, topFolder } from "../src/core/bibfile";
import { renderBibSelector } from "../src/core/bibselect";
import { parseSeveralTex, friendlyFindError, scanCost, scanLabel } from "../src/core/text";
import { renderScanConfirm, renderTexChooser } from "../src/core/render";
import { createPrefs } from "../src/core/prefs";

beforeEach(() => { document.body.innerHTML = ""; });

const ent = (type: string, id: string) => `<div class="entity" data-file-type="${type}" data-file-id="${id}"></div>`;
const file = (name: string, sel = false) =>
  `<li role="treeitem" aria-label="${name}" aria-selected="${sel}">${ent("doc", name)}</li>`;
/** Layout 1: the folder's children are in a `ul` that is the folder row's next sibling. */
const folderSibling = (name: string, inner: string) =>
  `<li role="treeitem" aria-label="${name}" aria-expanded="true">${ent("folder", name)}</li><ul role="group">${inner}</ul>`;
/** Layout 2: the children's `ul` is inside the folder row. */
const folderChild = (name: string, inner: string) =>
  `<li role="treeitem" aria-label="${name}" aria-expanded="true">${ent("folder", name)}<ul role="group">${inner}</ul></li>`;

test("activeFilePath: root file, one level, two levels, both layouts", () => {
  document.body.innerHTML = `<ul role="tree">${file("main.tex", true)}</ul>`;
  expect(activeFilePath(document)).toBe("main.tex");
  document.body.innerHTML = `<ul role="tree">${folderSibling("ATC26", folderSibling("sections", file("01_introduction.tex", true)))}</ul>`;
  expect(activeFilePath(document)).toBe("ATC26/sections/01_introduction.tex");
  document.body.innerHTML = `<ul role="tree">${folderChild("HPCA26", file("main.tex", true))}</ul>`;
  expect(activeFilePath(document)).toBe("HPCA26/main.tex");
  document.body.innerHTML = `<ul role="tree">${folderChild("Ppopp26", folderChild("sections", file("a.tex", true)))}</ul>`;
  expect(activeFilePath(document)).toBe("Ppopp26/sections/a.tex");
  // a sibling folder's files do not leak into the path
  document.body.innerHTML = `<ul role="tree">${folderSibling("A", file("x.tex"))}${folderSibling("B", file("x.tex", true))}</ul>`;
  expect(activeFilePath(document)).toBe("B/x.tex");
  expect(activeFileName(document)).toBe("x.tex");
  document.body.innerHTML = `<ul role="tree">${file("main.tex")}</ul>`;
  expect(activeFilePath(document)).toBeNull();
});

test("parseSeveralTex: candidate paths with the open file's name, from the server message", () => {
  const msg = "CiteScout: '01_introduction.tex' matches several .tex files; the project's .tex files: ATC26/SpecOS.tex, ATC26/abstract.tex, ATC26/sections/01_introduction.tex, HPCA26/sections/01_introduction.tex, Ppopp26/sections/01_introduction.tex, Ppopp26/main.tex";
  expect(parseSeveralTex(msg, "01_introduction.tex")).toEqual([
    "ATC26/sections/01_introduction.tex", "HPCA26/sections/01_introduction.tex", "Ppopp26/sections/01_introduction.tex"]);
  expect(parseSeveralTex("CiteScout: something else", "a.tex")).toBeNull();
  expect(parseSeveralTex(msg, "nope.tex")).toEqual([]);
});

test("scanCost is one tested computation", () => {
  expect(scanCost({ per_claim_usd: 0.05, per_audit_usd: 0.01 } as any, 20, 50)).toBeCloseTo(1.5);
});

test("scanLabel: the label shows the name, the tooltip the path", () => {
  const l = scanLabel("01_introduction.tex", 22, "ATC26/sections/01_introduction.tex");
  expect(l.text).toBe("Scan 01_introduction.tex");
  expect(l.title).toContain("ATC26/sections/01_introduction.tex");
});

test("friendlyFindError: too many claims becomes advice; other errors stay as they are", () => {
  expect(friendlyFindError("CiteScout: too many claims (16 > 12); pass a paragraph, or use `citescout scan` for a whole paper"))
    .toBe("That selection has about 16 sentences. Find handles up to 12 at a time: select a shorter passage, or use Scan for the whole file.");
  expect(friendlyFindError("CiteScout: token wrong")).toBe("CiteScout: token wrong");
});

// ---- confirmation card ----
test("scan confirmation card: texts, Scan proceeds, Cancel calls back", () => {
  const onScan = vi.fn(), onCancel = vi.fn();
  const el = renderScanConfirm(document, { file: "01_introduction.tex", maxClaims: 20, maxAudit: 50, usd: 0.2345 }, onScan, onCancel);
  expect(el.querySelector("h3, .confirm-title")!.textContent).toBe("Scan 01_introduction.tex?");
  expect(el.textContent).toContain("Checks up to 20 sentences for missing citations and verifies up to 50 existing citations.");
  expect(el.textContent).toContain("Estimated cost: about $0.23. This is an estimate, not a limit.");
  const [scan, cancel] = Array.from(el.querySelectorAll("button"));
  expect(scan!.textContent).toBe("Scan");
  expect(scan!.className).toContain("primary");
  expect(cancel!.textContent).toBe("Cancel");
  expect(cancel!.className).toContain("outline");
  cancel!.click();
  expect(onCancel).toHaveBeenCalledTimes(1);
  expect(onScan).not.toHaveBeenCalled();
  scan!.click();
  expect(onScan).toHaveBeenCalledTimes(1);
});

test("tex chooser: one button per path, click gives the path", () => {
  const pick = vi.fn();
  const el = renderTexChooser(document, "01_introduction.tex", ["A/s/01_introduction.tex", "B/s/01_introduction.tex"], pick);
  expect(el.textContent).toContain("Several files are named 01_introduction.tex. Which one is open?");
  const bs = Array.from(el.querySelectorAll("button"));
  expect(bs.map((b) => b.textContent)).toEqual(["A/s/01_introduction.tex", "B/s/01_introduction.tex"]);
  bs[1]!.click();
  expect(pick).toHaveBeenCalledWith("B/s/01_introduction.tex");
});

// ---- .bib files by path ----
const tree3 = () =>
  `<ul role="tree">${folderSibling("ATC26", file("refs.bib") + file("main.tex", true))}${folderSibling("HPCA26", file("refs.bib") + file("main.tex"))}${folderSibling("Ppopp26", file("main.tex"))}</ul>`;

test("bibRows carries the path; topFolder", () => {
  document.body.innerHTML = tree3();
  expect(bibRows(document).map((r) => [r.name, r.path])).toEqual([["refs.bib", "ATC26/refs.bib"], ["refs.bib", "HPCA26/refs.bib"]]);
  expect(topFolder("ATC26/sections/a.tex")).toBe("ATC26");
  expect(topFolder("main.tex")).toBe("");
  expect(topFolder(null)).toBe("");
});

test("chooseBibFor: one under the open file's top folder; else the only one; else ask (own folder only)", () => {
  const r = (path: string) => ({ name: path.split("/").pop()!, path });
  const rows = [r("ATC26/refs.bib"), r("HPCA26/refs.bib"), r("Ppopp26/a.bib"), r("Ppopp26/b.bib")];
  expect(chooseBibFor(rows, "ATC26/main.tex", null)).toEqual({ kind: "use", path: "ATC26/refs.bib" });
  expect(chooseBibFor(rows, "HPCA26/sections/x.tex", "ATC26/refs.bib")).toEqual({ kind: "use", path: "HPCA26/refs.bib" });
  expect(chooseBibFor(rows, "Ppopp26/main.tex", null)).toEqual({ kind: "ask", paths: ["Ppopp26/a.bib", "Ppopp26/b.bib"] });
  expect(chooseBibFor(rows, "Ppopp26/main.tex", "Ppopp26/b.bib")).toEqual({ kind: "use", path: "Ppopp26/b.bib" });
  expect(chooseBibFor(rows, "Ppopp26/main.tex", "gone.bib")).toEqual({ kind: "ask", paths: ["Ppopp26/a.bib", "Ppopp26/b.bib"] });
  // nothing under the open file's folder, but the project has exactly one
  expect(chooseBibFor([r("ATC26/refs.bib")], "Ppopp26/main.tex", null)).toEqual({ kind: "use", path: "ATC26/refs.bib" });
  expect(chooseBibFor([r("refs.bib")], "main.tex", null)).toEqual({ kind: "use", path: "refs.bib" });
  expect(chooseBibFor([], "main.tex", null)).toEqual({ kind: "none" });
  // nothing in the folder, several elsewhere -> ask
  expect(chooseBibFor([r("A/x.bib"), r("B/y.bib")], "C/main.tex", null)).toEqual({ kind: "ask", paths: ["A/x.bib", "B/y.bib"] });
});

test("bibLabels: names when unique and at the root; paths when two share a name or any is in a folder", () => {
  const r = (path: string) => ({ name: path.split("/").pop()!, path });
  expect(bibLabels([r("a.bib"), r("b.bib")])).toEqual({ "a.bib": "a.bib", "b.bib": "b.bib" });
  expect(bibLabels([r("a.bib"), r("F/b.bib")])).toEqual({ "a.bib": "a.bib", "F/b.bib": "F/b.bib" });
  expect(bibLabels([r("A/refs.bib"), r("B/refs.bib")])["B/refs.bib"]).toBe("B/refs.bib");
});

test("selector shows the labels and picks the path", () => {
  const pick = vi.fn();
  const el = renderBibSelector(document, ["A/refs.bib", "B/refs.bib"], null, pick, { "A/refs.bib": "A/refs.bib", "B/refs.bib": "B/refs.bib" });
  const pills = Array.from(el.querySelectorAll<HTMLButtonElement>("button.pill"));
  expect(pills.map((p) => p.textContent)).toEqual(["A/refs.bib", "B/refs.bib"]);
  pills[1]!.click();
  expect(pick).toHaveBeenCalledWith("B/refs.bib");
});

test("addToBib by path clicks the right one of two same-named .bib files and comes back", async () => {
  document.body.innerHTML = tree3() + `<div class="cm-content" contenteditable="true"></div>`;
  const texts: Record<string, string[]> = {
    "ATC26/main.tex": ["a main"], "HPCA26/main.tex": ["h main"], "Ppopp26/main.tex": ["p main"],
    "ATC26/refs.bib": ["@article{atc,", "}"], "HPCA26/refs.bib": ["@article{hpca,", "}"],
  };
  const content = document.querySelector<HTMLElement>(".cm-content")!;
  const mk = (l: string) => Object.assign(document.createElement("div"), { className: "cm-line", textContent: l });
  const pathOf = (li: Element) => { let p = li.getAttribute("aria-label")!; let ul = li.closest("ul"); while (ul) { const f = ul.previousElementSibling; if (f?.getAttribute("role") === "treeitem") p = `${f.getAttribute("aria-label")}/${p}`; ul = f?.closest("ul") ?? null; } return p; };
  let open = "ATC26/main.tex";
  const show = () => content.replaceChildren(...texts[open]!.map(mk));
  show();
  const clicks: string[] = [];
  document.body.addEventListener("click", (e) => {
    const li = (e.target as Element).closest("li");
    if (!li) return;
    clicks.push(pathOf(li));
    setTimeout(() => {
      document.querySelectorAll("li").forEach((x) => x.setAttribute("aria-selected", "false"));
      li.setAttribute("aria-selected", "true");
      open = pathOf(li);
      show();
    }, 15);
  });
  content.addEventListener("keydown", (e) => {
    if ((e as KeyboardEvent).key !== "End") return;
    const last = content.querySelectorAll(".cm-line");
    const r = document.createRange();
    r.selectNodeContents(last[last.length - 1]!); r.collapse(false);
    document.getSelection()!.removeAllRanges(); document.getSelection()!.addRange(r);
  });
  (document as any).execCommand = vi.fn((_c: string, _u: boolean, text: string) => {
    for (const l of text.split("\n")) content.append(mk(l));
    texts[open] = Array.from(content.querySelectorAll(".cm-line")).map((x) => x.textContent!);
    return true;
  });
  const r = await addToBib(document, "HPCA26/refs.bib", "new1", "@article{new1,\n}", { timeoutMs: 400, pollMs: 5, stableMs: 20, emptyMs: 60 });
  expect(r).toEqual({ status: "added", restored: true });
  expect(clicks).toEqual(["HPCA26/refs.bib", "ATC26/main.tex"]);
  expect(texts["HPCA26/refs.bib"]!.join("\n")).toContain("{new1,");
  expect(texts["ATC26/refs.bib"]!.join("\n")).not.toContain("new1");
});

test("prefs: the choice is kept per project and top-level folder", async () => {
  const m: Record<string, unknown> = {};
  const p = createPrefs({ get: async (k) => Object.fromEntries(k.filter((x) => x in m).map((x) => [x, m[x]])), set: async (o) => { Object.assign(m, o); } });
  await p.set("P1", "ATC26/refs.bib", "ATC26");
  await p.set("P1", "refs.bib", "");
  expect(await p.get("P1", "ATC26")).toEqual({ remembered: "ATC26/refs.bib" });
  expect(await p.get("P1", "")).toEqual({ remembered: "refs.bib" });
  expect(await p.get("P1", "HPCA26")).toEqual({ remembered: null });
});
