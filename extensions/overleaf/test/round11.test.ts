// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://www.overleaf.com/project/0123456789abcdef01234567"}
import { test, expect, vi, beforeEach, afterEach } from "vitest";
import type { FindResult } from "@citescout/shared";
import { fake, A, AB, SENT } from "./fakeol";
import type { Req } from "../src/core/protocol";
import { SentenceTrack } from "../src/core/place";
import { goInsert, type InsertJob } from "../src/core/goto";
import { selectedEditorText } from "../src/core/editor";
import { createToasts } from "../src/core/toasts";
import { validShape } from "../src/core/persist";

const PID = "0123456789abcdef01234567";
const BIBTEX = "@inproceedings{sears2012blsm,\n  title={bLSM}\n}";
const cand = (n: number, over: object = {}) => ({
  key: `k${n}`, title: `Paper ${n}`, authors: [], year: 2020, venue: "NSDI", ccf_tier: "A", tier: "ccf", doi: null,
  arxiv_id: null, url: null, cite_key: n === 1 ? "sears2012blsm" : `c${n}`, verdict: "strong", evidence: { quote: "q", where: "a", url: null },
  score: 1, bibtex: n === 1 ? BIBTEX : `@a{c${n},}`, existing_bib_key: null, ...over,
});
const FIND = (over: object = {}) => ({
  sentence: SENT, request_id: "r", cite_command: "\\cite", cost: {}, degraded: [],
  slots: [{ id: "s1", anchor_text: "Raft", span: [7, 11], candidates: [cand(1, over), cand(2, over), cand(3, over)], status: "found", page_suggestions: [] }],
}) as unknown as FindResult;

let store: Map<string, unknown>;
let sent: Req[];
let listener: (m: unknown, s: unknown, r: (x: unknown) => void) => void;
let ol: ReturnType<typeof fake>;
let findResult: FindResult;

const SB = "ATC26/software.bib";
let remembered: string | null = null;
async function boot(o: { visual?: boolean; twoBibs?: boolean } = {}) {
  sent = [];
  (Range.prototype as any).getBoundingClientRect ??= () => ({ top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0 });
  document.documentElement.querySelectorAll("#citescout-host").forEach((h) => h.remove());
  ol = fake();
  if (o.twoBibs) {
    const row = document.querySelector('li[data-p="ATC26/refs.bib"]')!;
    row.insertAdjacentHTML("afterend", `<li role="treeitem" aria-label="software.bib" aria-selected="false" data-p="${SB}"><div class="entity" data-file-type="doc" data-file-id="${SB}"></div></li>`);
    ol.files[SB] = ["@article{sw,", "  title={Sw}", "}"];
  }
  if (o.visual) document.querySelector(".cm-editor")!.classList.add("ol-cm-parsed");
  (globalThis as any).__CS_E2E__ = true;
  const send = vi.fn(async (req: Req) => {
    sent.push(req);
    switch (req.type) {
      case "bibprefs": return { ok: true, data: { remembered } };
      case "setbib": remembered = req.name; return { ok: true, data: null };
      case "find": return { ok: true, data: { jobId: "jf" } };
      case "job": return { ok: true, data: { status: "done", result: findResult } };
      case "panelsave": store.set(req.projectId, JSON.parse(JSON.stringify(req.state))); return { ok: true, data: null };
      case "panelclear": store.delete(req.projectId); return { ok: true, data: null };
      case "panelload": return { ok: true, data: store.get(req.projectId) ?? null };
      default: return { ok: true, data: null };
    }
  });
  (globalThis as any).chrome = {
    runtime: { id: "me", sendMessage: send, onMessage: { addListener: (f: typeof listener) => { listener = f; } } },
  };
  vi.resetModules();
  await import("../src/content");
}
const shadow = () => document.getElementById("citescout-host")?.shadowRoot ?? null;
const q = (sel: string) => shadow()!.querySelector<HTMLElement>(sel)!;
const toasts = () => Array.from(shadow()!.querySelectorAll(".toast")).map((t) => t.textContent);
async function until(f: () => unknown) { await vi.waitFor(() => { if (!f()) throw new Error("not yet"); }, { timeout: 4000, interval: 10 }); }
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));

beforeEach(() => { remembered = null; store = new Map(); findResult = FIND(); });
afterEach(() => { shadow()?.querySelector<HTMLElement>("button.x")?.click(); document.getElementById("citescout-host")?.remove(); delete (globalThis as any).chrome; });

async function findThenReload(o: { twoBibs?: boolean } = {}) {
  await boot(o);
  await until(() => shadow());
  listener({ type: "find-selection", text: SENT }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  await until(() => store.get(PID));
  if (o.twoBibs) { q(`button[data-bib="${SB}"]`).click(); await until(() => remembered); }
  await boot(o);
  await until(() => sent.some((r) => r.type === "panelload"));
  await until(() => !q(".launcher .badge").hidden);
  q(".launcher").click();
  await until(() => q(".cs-find"));
  await tick(50);
}

test("restored find block: Insert on the first candidate adds its BibTeX to the .bib", async () => {
  await findThenReload();
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => q(".cand.done"));
  await tick(100);
  expect(ol.files[A]!.join("\n")).toContain("~\\cite{sears2012blsm}");
  expect(ol.files[AB]!.join("\n")).toContain("@inproceedings{sears2012blsm");
  expect(toasts().some((t) => /BibTeX added to ATC26\/refs\.bib/.test(t!))).toBe(true);
});

test("restored find block with two .bib files and a remembered pick: the BibTeX goes to the pick", async () => {
  await findThenReload({ twoBibs: true });
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => q(".cand.done"));
  await tick(100);
  expect(ol.files[A]!.join("\n")).toContain("~\\cite{sears2012blsm}");
  expect(ol.files[SB]!.join("\n")).toContain("@inproceedings{sears2012blsm");
});

// ---- 1. a find block made in the Visual editor, inserted after switching to Code ----
const SRC = "We use Raft for consensus~\\cite{old}."; // the source line; Visual shows the cite as a widget
const setVisual = (on: boolean) => document.querySelector(".cm-editor")!.classList.toggle("ol-cm-parsed", on);
const setSource = (line: string) => { ol.files[A]![20] = line; ol.scroller.dispatchEvent(new Event("scroll")); };
const FASTOPTS = {};
void FASTOPTS;

test("a find made in Visual: Insert is refused there, then places in Code (merged into the cite at the end) and adds the BibTeX", async () => {
  await boot({ visual: true });
  setSource(SRC);
  await until(() => shadow());
  listener({ type: "find-selection", text: "We use Raft for consensus." }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => toasts().some((t) => /Insert works in the Code editor only/.test(t!)));
  expect(ol.files[A]![20]).toBe(SRC);
  setVisual(false);
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => q(".cand.done"));
  await tick(100);
  expect(ol.files[A]![20]).toBe("We use Raft for consensus~\\cite{old,sears2012blsm}.");
  expect(ol.files[AB]!.join("\n")).toContain("@inproceedings{sears2012blsm");
  expect(toasts().some((t) => /BibTeX added to ATC26\/refs\.bib/.test(t!))).toBe(true);
});

test("a Visual find block is saved with its mode and restored as such: Code mode after a reload places it", async () => {
  await boot({ visual: true });
  setSource("We use Raft for consensus.");
  await until(() => shadow());
  listener({ type: "find-selection", text: "We use Raft for consensus." }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  await until(() => store.get(PID));
  expect((store.get(PID) as any).visual).toBe(true);
  expect(validShape(store.get(PID))).not.toBeNull();
  // a source where the exact sentence text is not there but the words are (a cite inside)
  await boot();
  setSource("We use Raft~\\cite{old} for consensus.");
  await until(() => !q(".launcher .badge").hidden);
  q(".launcher").click();
  await until(() => q(".cs-find"));
  await tick(50);
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => q(".cand.done"));
  expect(ol.files[A]![20]).toBe("We use Raft~\\cite{old} for consensus~\\cite{sears2012blsm}.");
});

test("a find made in Code is not marked as Visual (the saved state has no such key)", async () => {
  await boot();
  await until(() => shadow());
  listener({ type: "find-selection", text: SENT }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  await until(() => store.get(PID));
  expect(Object.keys(store.get(PID) as object).sort()).toEqual(["at", "kind", "marks", "result", "sentence", "v", "where"]);
});

test("a Visual selection: the text of the citation widget is not part of the sentence", () => {
  document.body.innerHTML = `<div class="cm-editor ol-cm-parsed"><div class="cm-content" contenteditable="true">` +
    `<div class="cm-line">The Google File System stores large files~\u00a0<span class="ol-cm-command-cite" contenteditable="false">hpca26005</span>.</div></div></div>`;
  const line = document.querySelector(".cm-line")!;
  const r = document.createRange();
  r.selectNodeContents(line);
  document.getSelection()!.removeAllRanges();
  document.getSelection()!.addRange(r);
  const t = selectedEditorText(document)!;
  expect(t).not.toContain("hpca26005");
  expect(t.replace(/\s+/g, " ")).toBe("The Google File System stores large files~ .");
});

// ---- 2. every Insert that needs a .bib entry ends with exactly one outcome and its toast ----
const FAST = { timeoutMs: 400, pollMs: 5, stableMs: 20, emptyMs: 60, settleMs: 100, waitMs: 30, sweepMs: 3000 };
const NEWB = "@article{new1,\n  title={New}\n}";
const mkJob = (over: Partial<InsertJob> = {}): InsertJob => ({
  track: new SentenceTrack(SENT), span: null, key: "k1", bibtex: NEWB, bibKey: "new1",
  where: { filePath: A, scrollTop: null }, chosen: null, projectId: "p", ...over,
});
const OUTCOMES: { name: string; setup: (f: ReturnType<typeof fake>) => void; job?: Partial<InsertJob>; toast: RegExp; needBib?: boolean }[] = [
  { name: "added", setup: () => {}, toast: /^BibTeX added to ATC26\/refs\.bib\.$/ },
  { name: "already in the file", setup: (f) => { f.files[AB]!.push("@article{new1,", "}"); }, toast: /^new1 was already in ATC26\/refs\.bib\.$/ },
  { name: "no .bib chosen yet", setup: () => {
      document.querySelector('li[data-p="ATC26/refs.bib"]')!.insertAdjacentHTML("afterend",
        `<li role="treeitem" aria-label="software.bib" aria-selected="false" data-p="ATC26/software.bib"><div class="entity" data-file-type="doc"></div></li>`);
    }, toast: /^Choose a \.bib file to add the entry; the BibTeX is in your clipboard\.$/, needBib: true },
  { name: "could not be added", setup: (f) => { f.files[AB]!.splice(0, 3, "\\section{Related}", "Text."); }, toast: /Nothing was added to it; the BibTeX is in your clipboard\.$/ },
  { name: "the paper is already in this paper's .bib", setup: () => {}, job: { bibtex: null }, toast: /^\\cite\{k1\} is already in this paper's \.bib; no entry was added\.$/ },
];
for (const c of OUTCOMES) {
  test(`insert outcome "${c.name}": exactly one outcome toast`, async () => {
    const f = fake({ open: A });
    c.setup(f);
    const toastsSeen: string[] = [];
    let needBib = 0, copied = "";
    const ui = {
      status: () => {}, toast: (m: string) => toastsSeen.push(m),
      copy: async (t: string) => { copied = t; return true; }, needBib: () => { needBib++; },
    };
    const r = await goInsert(document, mkJob(c.job), ui, { ...FAST, done: new Set() });
    expect(r).toBe("inserted");
    const outcome = toastsSeen.filter((m) => !/^Inserted ~/.test(m) && !/^The entry was added|^The editor is still on/.test(m));
    expect(outcome.filter((m) => c.toast.test(m))).toHaveLength(1);
    expect(outcome).toHaveLength(1);
    expect(needBib).toBe(c.needBib ? 1 : 0);
    if (c.needBib) expect(copied).toContain("@article{new1");
  });
}

test("toasts: a full list drops the oldest message that is not an error first", () => {
  const host = document.createElement("div");
  const t = createToasts(host, document);
  t.show("err one", true);
  t.show("note", false);
  t.show("err two", true);
  t.show("err three", true);
  expect(Array.from(host.children).map((c) => c.textContent)).toEqual(["err one", "err two", "err three"]);
  t.show("err four", true);
  expect(Array.from(host.children).map((c) => c.textContent)).toEqual(["err two", "err three", "err four"]);
});
