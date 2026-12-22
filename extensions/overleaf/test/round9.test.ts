// @vitest-environment jsdom
import { test, expect, vi, beforeEach, afterEach } from "vitest";
import { SentenceTrack } from "../src/core/place";
import { goInsert, type InsertJob } from "../src/core/goto";
import { addToBib, looksLikeBib, editorLoading, openByPath, canTypeBib } from "../src/core/bibfile";
import { mapScanNote } from "../src/core/scanview";
import { fake, A, B, AB, BB, SENT } from "./fakeol";

beforeEach(() => { document.body.innerHTML = ""; });
afterEach(() => { vi.useRealTimers(); });

const FAST = { timeoutMs: 400, pollMs: 5, stableMs: 20, emptyMs: 60, settleMs: 100, waitMs: 30, sweepMs: 3000 };
const BIBTEX = "@article{new1,\n  title={New}\n}";
const ui = () => {
  const toasts: string[] = [], copied: string[] = [];
  return { toasts, copied, ui: { status: () => {}, toast: (m: string) => toasts.push(m), copy: async (t: string) => { copied.push(t); return true; } } };
};
const job = (over: Partial<InsertJob> = {}): InsertJob => ({
  track: new SentenceTrack(SENT), span: null, key: "k1", bibtex: BIBTEX, bibKey: "new1",
  where: { filePath: A, scrollTop: null }, chosen: null, projectId: "p", ...over,
});

// ---- looksLikeBib ----
test("looksLikeBib", () => {
  expect(looksLikeBib("@article{a,\n  title={X}\n}\n\n@misc{b,\n}")).toBe(true);
  expect(looksLikeBib("")).toBe(true);
  expect(looksLikeBib("  \n \n")).toBe(true);
  expect(looksLikeBib("We use Raft for consensus.\nPaxos is older.")).toBe(false);
  expect(looksLikeBib("Mail me at a@b.org please.\nThanks.")).toBe(false);
  expect(looksLikeBib("@article{a,\n  title={On \\emph{Raft}}\n}")).toBe(true);
  expect(looksLikeBib("@misc{qu2026two,\n}\n\\section{Related}")).toBe(false);
  expect(looksLikeBib("@misc{x,\n}\nsee \\cite{y}")).toBe(false);
  for (const bad of ["\\begin{figure}", "\\end{document}", "\\documentclass{x}", "\\input{a}", "\\include{a}", "\\maketitle", "\\subsection{a}"]) {
    expect(looksLikeBib(`@misc{x,\n}\n${bad}`)).toBe(false);
  }
  expect(looksLikeBib("(@misc{x,")).toBe(false);
  expect(looksLikeBib("@book(k,\n}")).toBe(true);
});

// ---- editorLoading ----
test("editorLoading: no .cm-content, a Loading text, a visible loading class", () => {
  document.body.innerHTML = "";
  expect(editorLoading(document)).toBe(true);
  document.body.innerHTML = `<div class="pane"><div class="cm-editor"><div class="cm-content"><div class="cm-line">a</div></div></div></div>`;
  expect(editorLoading(document)).toBe(false);
  const pane = document.querySelector(".pane")!;
  const ind = Object.assign(document.createElement("div"), { textContent: " Loading… " });
  pane.append(ind);
  expect(editorLoading(document)).toBe(true);
  ind.textContent = "Loading...";
  expect(editorLoading(document)).toBe(true);
  ind.textContent = "Loading";
  expect(editorLoading(document)).toBe(true);
  ind.textContent = "Loaded";
  expect(editorLoading(document)).toBe(false);
  ind.className = "loading-spinner";
  expect(editorLoading(document)).toBe(true);
  ind.hidden = true;
  expect(editorLoading(document)).toBe(false);
  ind.hidden = false; ind.style.display = "none";
  expect(editorLoading(document)).toBe(false);
  // a document line that says "Loading" is text of the paper, not an indicator
  ind.remove();
  document.querySelector(".cm-line")!.textContent = "Loading";
  expect(editorLoading(document)).toBe(false);
});

// ---- the user's failure ----
test("the .bib row is selected at once while LaTeX stays rendered and changes: not open, nothing typed, one click, then timeout", async () => {
  const f = fake({ open: A, stuck: AB, flickerMs: 150 });
  const r = await addToBib(document, AB, "new1", BIBTEX, FAST);
  expect(r.status).toBe("open-timeout");
  expect(f.exec).not.toHaveBeenCalled();
  expect(f.events).toEqual(["click " + AB]); // one click: no retry, no switch back
  expect(f.entityEvents).toEqual([]);
  expect(f.files[A]!.join("\n")).not.toContain("new1");
});

test("same failure through Insert: cite placed, BibTeX in the clipboard, the timeout toast, no further click", async () => {
  const f = fake({ open: A, stuck: AB, sentenceAt: { [A]: 3 } });
  const u = ui();
  const r = await goInsert(document, job(), u.ui, { ...FAST, done: new Set() });
  expect(r).toBe("inserted");
  expect(f.files[A]![3]).toContain("\\cite{k1}");
  expect(f.exec).toHaveBeenCalledTimes(1);
  expect(f.events).toEqual(["click " + AB]);
  expect(u.copied).toContain(BIBTEX);
  expect(u.toasts).toContain(`Overleaf did not finish opening ${AB}. Nothing was added to it; the BibTeX is in your clipboard.`);
});

test("a loading indicator present: the .bib is not open even though its text is shown", async () => {
  const f = fake({ open: A });
  f.scroller.closest(".pane")!.append(Object.assign(document.createElement("div"), { textContent: "Loading…" }));
  const r = await addToBib(document, AB, "new1", BIBTEX, { ...FAST, timeoutMs: 150 });
  expect(r.status).toBe("open-timeout");
  expect(f.exec).not.toHaveBeenCalled();
});

test("a slow load that finishes after 8 simulated seconds: proceeds, one click per switch", async () => {
  vi.useFakeTimers();
  const f = fake({ open: A, loadMs: 8000 });
  const p = addToBib(document, AB, "new1", BIBTEX, { mac: false });
  await vi.advanceTimersByTimeAsync(40000);
  const r = await p;
  expect(r.status).toBe("added");
  expect(r.restored).toBe(true);
  expect(f.events).toEqual(["click " + AB, "click " + A]);
  expect(f.entityEvents).toEqual([]);
  expect(f.files[AB]!.join("\n")).toContain("{new1,");
  expect(f.files[A]!.join("\n")).not.toContain("new1");
});

test("jump to another .tex that never finishes: timeout toast with the cite, nothing inserted, one click", async () => {
  const f = fake({ open: AB, stuck: A });
  const u = ui();
  const r = await goInsert(document, job(), u.ui, { ...FAST, done: new Set() });
  expect(r).toBe("copied");
  expect(f.events).toEqual(["click " + A]);
  expect(f.exec).not.toHaveBeenCalled();
  expect(u.copied).toEqual(["~\\cite{k1}"]);
  expect(u.toasts).toEqual([`Overleaf did not finish opening ${A}. Nothing was inserted; ~\\cite{k1} is in your clipboard.`]);
});

test("a .tex target whose view still shows .bib text is not open", async () => {
  const f = fake({ open: AB, stuck: A });
  const ok = await openByPath(document, A, { ...FAST, timeoutMs: 150 });
  expect(ok).toBe("timeout");
  expect(f.events).toEqual(["click " + A]);
});

test("switching back times out after the append: the entry-added toast and nothing else is clicked", async () => {
  // the .bib opens, but going back to the .tex (the second click) never completes
  const f = fake({ open: A, sentenceAt: { [A]: 3 }, stuckAtClick: 2 });
  const u = ui();
  await goInsert(document, job(), u.ui, { ...FAST, done: new Set() });
  expect(f.events).toEqual(["click " + AB, "click " + A]);
  expect(f.files[AB]!.join("\n")).toContain("{new1,");
  expect(u.toasts).toContain(`The entry was added to ${AB}. Overleaf is still on ${AB}; click a.tex in the file tree to go back.`);
});

// ---- B: not typed unless the editor is a .bib ----
test("canTypeBib: the selected row must be a .bib and the rendered text must look like one", () => {
  const f = fake({ open: AB });
  expect(canTypeBib(document)).toBe(true);
  f.files[AB]!.splice(0, 3, "@article{x,", "}"); // row name not ending in .bib, even with bib-like text
  const sel = (p: string) => document.querySelectorAll("li").forEach((x) => x.setAttribute("aria-selected", String(x.getAttribute("data-p") === p)));
  sel(A);
  document.querySelector(".cm-content")!.innerHTML = `<div class="cm-line">@article{x,</div><div class="cm-line">}</div>`;
  expect(canTypeBib(document)).toBe(false);
  sel(AB);
  expect(canTypeBib(document)).toBe(true);
  document.querySelector(".cm-content")!.innerHTML = `<div class="cm-line">\\section{Related}</div>`;
  expect(canTypeBib(document)).toBe(false);
});

test("a .bib whose rendered text is LaTeX right now: nothing typed (not-bib)", async () => {
  const f = fake({ open: A });
  f.files[AB]!.splice(0, 3, "\\section{Related}", "Text.");
  const u = ui();
  await goInsert(document, job({ where: { filePath: A, scrollTop: null }, track: new SentenceTrack(SENT) }), u.ui, { ...FAST, timeoutMs: 150, done: new Set() });
  expect(f.exec).toHaveBeenCalledTimes(1); // only the cite; the .bib never counted as open
  expect(f.files[AB]!.join("\n")).not.toContain("new1");
});

// ---- C: cite typed only in the block's file ----
test("the cite is not typed when the rendered text looks like a .bib", async () => {
  const f = fake({ open: A, sentenceAt: { [A]: 3 } });
  f.files[A]!.splice(0, 80, "@article{x,", `title={${SENT}}`, "}");
  (document.querySelector(".cm-scroller") as HTMLElement).dispatchEvent(new Event("scroll"));
  const u = ui();
  const r = await goInsert(document, job({ bibtex: null }), u.ui, { ...FAST, done: new Set() });
  expect(r).toBe("copied");
  expect(f.exec).not.toHaveBeenCalled();
});

// ---- D: scan notes ----
test("scan notes in plain words", () => {
  expect(mapScanNote("scanning 01_intro.tex as part of ATC26/main.tex")).toBe("Scanned as part of ATC26/main.tex, so its bibliography is used.");
  expect(mapScanNote("excluding the scanned paper from suggestions: Two Things About X")).toBe("Your own paper is never suggested.");
  expect(mapScanNote("ATC26/abstract.tex is not included by any main file; scanned on its own")).toBe("This file is not included by any main file, so it was scanned on its own.");
  const keep = "The abstract was not checked for missing citations (abstracts normally carry none).";
  expect(mapScanNote(keep)).toBe(keep);
  expect(mapScanNote("something new")).toBe("something new");
});
