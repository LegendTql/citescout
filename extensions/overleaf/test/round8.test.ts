// @vitest-environment jsdom
import { test, expect, vi, beforeEach } from "vitest";
import { SentenceTrack } from "../src/core/place";
import { goInsert, currentWhere, type InsertJob } from "../src/core/goto";
import { renderEmpty, addExtraButtons } from "../src/core/render";
import { bibRows, chooseBibFor } from "../src/core/bibfile";
import { activeFilePath } from "../src/core/editor";
import { notFoundMessage } from "../src/core/text";

beforeEach(() => { document.body.innerHTML = ""; });

import { fake, LH, A, SENT, B, AB, BB } from "./fakeol";
const FAST = { timeoutMs: 400, pollMs: 5, stableMs: 20, emptyMs: 60, waitMs: 30, sweepMs: 3000 };
const BIBTEX = "@article{new1,\n  title={New}\n}";
function ui() {
  const status: string[] = [], toasts: string[] = [];
  const copied: string[] = [];
  return { status, toasts, copied, ui: {
    status: (t: string) => status.push(t),
    toast: (m: string) => toasts.push(m),
    copy: async (t: string) => { copied.push(t); return true; },
  } };
}
const job = (over: Partial<InsertJob> = {}): InsertJob => ({
  track: new SentenceTrack(SENT), span: null, key: "k1", bibtex: BIBTEX, bibKey: "new1",
  where: { filePath: A, scrollTop: null }, chosen: null, projectId: "p", ...over,
});
const run = (f: ReturnType<typeof fake>, j: InsertJob, u: ReturnType<typeof ui>) => goInsert(document, j, u.ui, { ...FAST, done: new Set() });

test("find block whose file is not open: its row is clicked, then the cite is placed", async () => {
  const f = fake({ open: A, sentenceAt: { [B]: 3 } });
  const u = ui();
  const r = await run(f, job({ where: { filePath: B, scrollTop: null } }), u);
  expect(r).toBe("inserted");
  expect(f.events[0]).toBe("click " + B);
  expect(f.files[B]!.some((l) => l.includes("\\cite{k1}"))).toBe(true);
  expect(f.files[A]!.some((l) => l.includes("\\cite"))).toBe(false);
  expect(u.status.filter(Boolean)).toEqual(["Opening HPCA26/sections/b.tex…", "Looking for the sentence…", "Opening HPCA26/refs.bib…", "Adding to HPCA26/refs.bib…", "Opening HPCA26/sections/b.tex…"]);
});

test("the file's row is missing: nothing inserted, cite copied, the Could not open toast", async () => {
  const f = fake({ open: A, missingRow: B });
  const u = ui();
  const r = await run(f, job({ where: { filePath: B, scrollTop: null } }), u);
  expect(r).toBe("copied");
  expect(f.exec).not.toHaveBeenCalled();
  expect(u.copied).toEqual(["~\\cite{k1}"]);
  expect(u.toasts).toEqual(["Could not open HPCA26/sections/b.tex (expand its folder in the file tree). ~\\cite{k1} copied."]);
  expect(f.open()).toBe(A);
});

test("the row exists but the file does not open: the timeout toast", async () => {
  const f = fake({ open: A, clickWorks: false });
  const u = ui();
  const r = await goInsert(document, job({ where: { filePath: B, scrollTop: null } }), u.ui, { ...FAST, timeoutMs: 150, done: new Set() });
  expect(r).toBe("copied");
  expect(f.exec).not.toHaveBeenCalled();
  expect(u.toasts[0]).toBe("Overleaf did not finish opening HPCA26/sections/b.tex. Nothing was inserted; ~\\cite{k1} is in your clipboard.");
});

test("sentence not rendered: appears after scrollTop is set to the remembered value", async () => {
  const f = fake({ sentenceAt: { [A]: 50 } });
  const u = ui();
  const r = await run(f, job({ where: { filePath: A, scrollTop: 50 * LH } }), u);
  expect(r).toBe("inserted");
  expect(f.scrolls[0]).toBe(50 * LH);
  expect(f.files[A]![50]).toContain("\\cite{k1}");
});

test("not at the remembered position: found by the sweep on its third step (0, 0.8 x clientHeight, 1.6 x)", async () => {
  const f = fake({ sentenceAt: { [A]: 20 } });
  const u = ui();
  const r = await run(f, job({ where: { filePath: A, scrollTop: 1300 } }), u);
  expect(r).toBe("inserted");
  expect(f.scrolls.slice(0, 4)).toEqual([1300, 0, 160, 320]);
  expect(f.files[A]![20]).toContain("\\cite{k1}");
});

test("never found: scroll restored to where the user was, nothing inserted, cite copied", async () => {
  const f = fake({ sentenceAt: { [A]: 20 } });
  f.files[A]![20] = "Something else entirely.";
  f.scroller.scrollTop = 600; // the user is here when Insert is clicked
  await new Promise((r) => setTimeout(r, 5));
  f.scrolls.length = 0;
  const u = ui();
  const r = await run(f, job({ where: { filePath: A, scrollTop: 600 } }), u);
  expect(r).toBe("copied");
  expect(f.exec).not.toHaveBeenCalledWith("insertText", false, expect.stringContaining("\\cite{k1}"));
  expect(u.copied[0]).toBe("~\\cite{k1}");
  expect(u.toasts.some((t) => t.startsWith(notFoundMessage("~\\cite{k1}", true).slice(0, 60)))).toBe(true);
  expect(f.scrolls.includes(f.scroller.scrollHeight - 200)).toBe(true); // the bottom was the last sweep step
  expect(f.top()).toBe(600);
});

test("never found after switching files: stays at the top of that file, the toast names it", async () => {
  const f = fake({ open: A });
  f.files[B]![20] = "Nothing.";
  const u = ui();
  await run(f, job({ where: { filePath: B, scrollTop: null } }), u);
  expect(f.open()).toBe(B);
  expect(f.exec).not.toHaveBeenCalledWith("insertText", false, expect.stringContaining("\\cite{k1}"));
  expect(u.toasts.join(" ")).toContain("The editor is on HPCA26/sections/b.tex.");
});

test("scan card: the first try uses the line estimate (line - 1) x line height", async () => {
  const f = fake({ sentenceAt: { [A]: 30 } });
  const u = ui();
  const track = new SentenceTrack(SENT, true);
  const r = await run(f, job({ track, where: { filePath: A, scrollTop: null, line: 31 } }), u);
  expect(r).toBe("inserted");
  expect(f.scrolls[0]).toBe(30 * LH);
  expect(f.files[A]![30]).toContain("\\cite{k1}");
});

test("after the .bib step the editor is back on filePath, scrolled to where the sentence was found", async () => {
  const f = fake({ open: A, sentenceAt: { [A]: 50 } });
  const u = ui();
  const r = await run(f, job({ where: { filePath: A, scrollTop: 50 * LH } }), u);
  expect(r).toBe("inserted");
  expect(f.files[AB]!.join("\n")).toContain("{new1,");
  expect(f.open()).toBe(A);
  expect(activeFilePath(document)).toBe(A);
  expect(f.top()).toBe(50 * LH);
  expect(document.querySelector(".cm-content")!.textContent).toContain("\\cite{k1}");
});

test("Insert started from another file does not go back to it", async () => {
  const f = fake({ open: A, sentenceAt: { [B]: 3 } });
  await run(f, job({ where: { filePath: B, scrollTop: null } }), ui());
  expect(f.open()).toBe(B);
});

test("a .bib file open when Insert is clicked: the .tex file is opened first", async () => {
  const f = fake({ open: AB, sentenceAt: { [A]: 3 } });
  const r = await run(f, job({ where: { filePath: A, scrollTop: null } }), ui());
  expect(r).toBe("inserted");
  expect(f.events[0]).toBe("click " + A);
  expect(f.files[A]![3]).toContain("\\cite{k1}");
});

test("null filePath: the file open at the click is used", async () => {
  const f = fake({ open: A, sentenceAt: { [A]: 3 } });
  const r = await run(f, job({ where: { filePath: null, scrollTop: null } }), ui());
  expect(r).toBe("inserted");
  expect(f.events[0]).toBe("click " + AB); // no file switch before the cite: the first click is the .bib step
});

test("the .bib is chosen for the block's top-level folder, not the file open at the click", async () => {
  const f = fake({ open: A, sentenceAt: { [B]: 3 } });
  await run(f, job({ where: { filePath: B, scrollTop: null } }), ui());
  expect(f.files[BB]!.join("\n")).toContain("{new1,");
  expect(f.files[AB]!.join("\n")).not.toContain("new1");
  const rows = bibRows(document);
  expect(chooseBibFor(rows, B, null)).toEqual({ kind: "use", path: BB });
});

test("currentWhere: the open file's path and the scroller's scrollTop", () => {
  const f = fake({ open: B });
  f.scroller.scrollTop = 140;
  expect(currentWhere(document)).toEqual({ filePath: B, scrollTop: 140 });
});

test("empty state has the hint and no scan button; no 'Insert at end of this .bib' anywhere", () => {
  const view = renderEmpty(document);
  expect(view.textContent).toContain("Select text in the editor and click the book icon to find citations.");
  expect(view.querySelector("button")).toBeNull();
  const box = document.createElement("div");
  box.innerHTML = `<div class="actions"><button data-action="insert" data-slot="s" data-key="k">Insert</button><button class="reject">Reject</button></div>`;
  addExtraButtons(document, box);
  expect(box.querySelectorAll("button[data-action=bibtex]")).toHaveLength(1);
  expect(box.querySelector("[data-action=bib-insert], .bib-only")).toBeNull();
  expect(box.textContent).not.toContain("Insert at end");
});

test("Visual editor mode: nothing is typed, the cite is copied and the user is told to switch to Code", async () => {
  // found on the live site: in Visual mode citations are widgets, so an existing \cite is not in the
  // rendered text and the same key was inserted a second time
  const f = fake({ open: A });
  document.querySelector(".cm-editor")?.classList.add("ol-cm-parsed"); // Overleaf's marker of Visual mode
  if (!document.querySelector(".cm-editor")) { const e = document.createElement("div"); e.className = "cm-editor ol-cm-parsed"; document.body.append(e); }
  const before = document.querySelector(".cm-content")?.textContent;
  const u = ui();
  const r = await run(f, job(), u);
  expect(r).toBe(false);
  expect(document.querySelector(".cm-content")?.textContent).toBe(before);
  expect(u.copied).toEqual(["~\\cite{k1}"]);
  expect(u.toasts.join(" ")).toContain("Code editor");
});
