// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://www.overleaf.com/project/0123456789abcdef01234567"}
import { test, expect, vi, beforeEach, afterEach } from "vitest";
import type { FindResult, ScanResult } from "@citescout/shared";
import { SentenceTrack, placeCite } from "../src/core/place";
import { citeAt } from "../src/core/cite";
import { goInsert, type InsertJob } from "../src/core/goto";
import { markDone } from "../src/core/done";
import { kindChip } from "../src/core/scanview";
import { renderFind, renderScan, revealMore } from "../src/core/render";
import { chooseBibFor } from "../src/core/bibfile";
import { isEditorPath } from "../src/core/route";
import { applyMarks, createPersister, validSaved, PANEL_MAX_BYTES, PANEL_TTL_MS } from "../src/core/persist";
import { createPanelStore } from "../src/core/prefs";
import { handle, type Req } from "../src/core/protocol";

const PID = "0123456789abcdef01234567";
const rendered = () => Array.from(document.querySelectorAll(".cm-line")).map((l) => l.textContent).join("\n");
function editor(lines: string[]) {
  document.body.innerHTML =
    `<div class="cm-content" contenteditable="true">${lines.map((l) => `<div class="cm-line">${l}</div>`).join("")}</div>`;
}
function withExec() {
  const calls: string[] = [];
  (document as any).execCommand = vi.fn((_c: string, _u: boolean, text: string) => {
    const r = document.getSelection()!.getRangeAt(0);
    calls.push(text);
    const t = r.startContainer as Text;
    t.data = t.data.slice(0, r.startOffset) + text + t.data.slice(r.endOffset);
    return true;
  });
  return calls;
}

// ---- 1. a paper that is already cited at the spot ----
const MR = "MapReduce~\\cite{dean2004mapreduce} popularised a simple programming model.";

test("citeAt: a cite right after the point is merged into or already has the key", () => {
  expect(citeAt(MR, 9, "dean2004mapreduce")).toEqual({ kind: "already" });
  expect(citeAt(MR, 9, "other")).toEqual({ kind: "edit", start: MR.indexOf("}"), end: MR.indexOf("}"), newText: ",other" });
  const t = "We use Raft~\\citep[see][]{a} for consensus.";
  expect(citeAt(t, 11, "b")).toEqual({ kind: "edit", start: t.indexOf("}"), end: t.indexOf("}"), newText: ",b" });
  for (const c of ["cite", "citep", "citet", "autocite", "parencite", "textcite"]) {
    const s = `Raft \\${c}{a} is good.`;
    expect(citeAt(s, 4, "a")).toEqual({ kind: "already" });
    expect(citeAt(s, 4, "b")).toMatchObject({ kind: "edit", newText: ",b" });
  }
  // a line break, tabs and spaces between are skipped
  expect(citeAt("Raft\n\t ~\\cite{a} is good.", 4, "a")).toEqual({ kind: "already" });
  // two words later: not touched
  expect(citeAt("We use Raft for consensus~\\cite{a}.", 11, "b")).toEqual({ kind: "edit", start: 11, end: 11, newText: "~\\cite{b}" });
  expect(citeAt("Raft is good, see~\\cite{a}.", 4, "b")).toMatchObject({ newText: "~\\cite{b}" });
});

test("citeAt: a cite right before the point (also with the newer commands) is merged into or already has the key", () => {
  const t = "We use Raft~\\parencite{a} for consensus.";
  expect(citeAt(t, 26, "a")).toEqual({ kind: "already" });
  expect(citeAt(t, 26, "b")).toEqual({ kind: "edit", start: t.indexOf("}"), end: t.indexOf("}"), newText: ",b" });
  expect(citeAt("A~\\cite{}", 9, "k")).toEqual({ kind: "edit", start: 8, end: 8, newText: "k" });
  expect(citeAt("A thing.", 7, "k")).toEqual({ kind: "edit", start: 7, end: 7, newText: "~\\cite{k}" });
});

test("placeCite: the reported case leaves the text unchanged (already)", async () => {
  editor([MR]);
  const calls = withExec();
  expect(await placeCite(document, new SentenceTrack(MR), [0, 9], "dean2004mapreduce", { waitMs: 30 })).toBe("already");
  expect(calls).toEqual([]);
  expect(rendered()).toBe(MR);
});

test("placeCite: a different key joins the cite that follows the anchor", async () => {
  editor([MR]);
  const calls = withExec();
  const track = new SentenceTrack(MR);
  expect(await placeCite(document, track, [0, 9], "other", { waitMs: 30 })).toBe("inserted");
  expect(calls).toEqual([",other"]);
  expect(rendered()).toBe(MR.replace("mapreduce}", "mapreduce,other}"));
  expect(track.now).toBe(rendered());
});

test("placeCite: \\citep[see][]{a} then Insert b gives \\citep[see][]{a,b}; a cite two words later is not touched", async () => {
  const s = "We use Raft~\\citep[see][]{a} for consensus.";
  editor([s]);
  withExec();
  expect(await placeCite(document, new SentenceTrack(s), [7, 11], "b", { waitMs: 30 })).toBe("inserted");
  expect(rendered()).toBe("We use Raft~\\citep[see][]{a,b} for consensus.");
  const s2 = "We use Raft for consensus~\\cite{a}.";
  editor([s2]);
  withExec();
  expect(await placeCite(document, new SentenceTrack(s2), [7, 11], "b", { waitMs: 30 })).toBe("inserted");
  expect(rendered()).toBe("We use Raft~\\cite{b} for consensus~\\cite{a}.");
});

test("a scan card (cleaned sentence): a \\parencite right before the end point is already cited", async () => {
  const text = "Raft is a consensus algorithm~\\parencite{raft14}.";
  editor([text]);
  const calls = withExec();
  const track = new SentenceTrack("Raft is a consensus algorithm.", true);
  expect(await placeCite(document, track, null, "raft14", { waitMs: 30 })).toBe("already");
  expect(calls).toEqual([]);
  expect(await placeCite(document, track, null, "paxos", { waitMs: 30 })).toBe("inserted");
  expect(rendered()).toBe("Raft is a consensus algorithm~\\parencite{raft14,paxos}.");
});

test("goInsert: already cited -> no edit, the toast, result 'already'; the BibTeX step still runs for the entry", async () => {
  editor([MR]);
  document.body.insertAdjacentHTML("afterbegin",
    `<ul role="tree"><li role="treeitem" aria-label="main.tex" aria-selected="true"><div class="entity" data-file-type="doc"></div></li></ul>`);
  const calls = withExec();
  const toasts: string[] = [];
  const job: InsertJob = {
    track: new SentenceTrack(MR), span: [0, 9], key: "dean2004mapreduce", bibtex: null, bibKey: "dean2004mapreduce",
    where: { filePath: "main.tex", scrollTop: null }, chosen: null, projectId: "p",
  };
  const r = await goInsert(document, job, { status: () => {}, toast: (m) => toasts.push(m), copy: async () => true }, { done: new Set(), waitMs: 30 });
  expect(r).toBe("already");
  expect(calls).toEqual([]);
  expect(rendered()).toBe(MR);
  expect(toasts).toEqual(["\\cite{dean2004mapreduce} is already cited there."]);
});

test("markDone 'already': the line says Already cited as \\cite{key}, no buttons, the card counts it as cited", () => {
  const r = renderFind(document, find(2));
  document.body.append(r);
  const row = r.querySelector<HTMLElement>(".cand")!;
  markDone(row, document, "c1", "already");
  expect(row.classList.contains("done")).toBe(true);
  expect(row.querySelector(".done-line")!.textContent).toBe("Already cited as \\cite{c1}");
  expect(row.querySelector(".actions")).toBeNull();
  expect(r.querySelector(".cited")!.textContent).toBe("✓ 1 cited");
});

// ---- 2. the label of a scan card ----
test("kindChip(cite_not_found): 'Key not in your .bib' only when the details say so", () => {
  expect(kindChip("cite_not_found", ["key not in .bib"])).toEqual({ text: "Key not in your .bib", tone: "warn" });
  expect(kindChip("cite_not_found", ["title: X", "key not in .bib"])).toEqual({ text: "Key not in your .bib", tone: "warn" });
  expect(kindChip("cite_not_found", ["title: X"])).toEqual({ text: "Reference not found", tone: "warn" });
  expect(kindChip("cite_not_found")).toEqual({ text: "Reference not found", tone: "warn" });
  expect(kindChip("cite_unverified", ["key not in .bib"])).toEqual({ text: "Could not verify", tone: "muted" });
});

const issue = (kind: string, details: string[]) => ({
  file: "a.tex", line: 3, section: "", sentence: "Raft is good.", kind, cite_key: "raft14", details, slots: [],
});
const scan = (issues: object[]) => ({ issues, summary: {}, notes: [], cost: {} }) as unknown as ScanResult;

test("scan cards: the two cite_not_found findings and their lines", () => {
  const el = renderScan(document, scan([issue("cite_not_found", ["key not in .bib"]), issue("cite_not_found", ["title: Raft"])]), "a.tex");
  const [a, b] = Array.from(el.querySelectorAll<HTMLElement>(".issue"));
  expect(a!.querySelector(".chip")!.textContent).toBe("Key not in your .bib");
  expect(a!.textContent).not.toContain("Not found in DBLP");
  expect(a!.querySelector(".issue-detail")).toBeNull(); // the raw detail is not repeated
  expect(b!.querySelector(".chip")!.textContent).toBe("Reference not found");
  expect(b!.querySelector(".chip")!.classList.contains("warn")).toBe(true);
  expect(b!.querySelector(".issue-hint")!.textContent).toBe("Not found in DBLP, Crossref or arXiv. Check its title and authors.");
  expect(Array.from(b!.querySelectorAll(".issue-detail")).map((d) => d.textContent)).toEqual(["title: Raft"]);
  // other kinds do not get the line, and keep their details
  const c = renderScan(document, scan([issue("cite_unverified", ["x"])]), "a.tex").querySelector<HTMLElement>(".issue")!;
  expect(c.querySelector(".issue-hint")).toBeNull();
  expect(c.querySelector(".issue-detail")!.textContent).toBe("x");
});

// ---- 3. the .bib selector ----
test("chooseBibFor: the block's top-level folder's .bib files only; all of them only when it has none", () => {
  const r = (path: string) => ({ name: path.split("/").pop()!, path });
  const rows = ["ATC26/refs.bib", "ATC26/software.bib", "HPCA26/refs.bib", "Ppopp26/refs.bib", "Ppopp26/software.bib", "top.bib"].map(r);
  expect(chooseBibFor(rows, "Ppopp26/sections/x.tex", null)).toEqual({ kind: "ask", paths: ["Ppopp26/refs.bib", "Ppopp26/software.bib"] });
  expect(chooseBibFor(rows, "Ppopp26/x.tex", "ATC26/refs.bib")).toEqual({ kind: "ask", paths: ["Ppopp26/refs.bib", "Ppopp26/software.bib"] });
  expect(chooseBibFor(rows, "Ppopp26/x.tex", "Ppopp26/software.bib")).toEqual({ kind: "use", path: "Ppopp26/software.bib" });
  expect(chooseBibFor(rows, "HPCA26/x.tex", null)).toEqual({ kind: "use", path: "HPCA26/refs.bib" });
  expect(chooseBibFor(rows, "main.tex", null)).toEqual({ kind: "use", path: "top.bib" }); // the root's own .bib
  expect(chooseBibFor(rows.slice(0, 5), "main.tex", null)).toMatchObject({ kind: "ask" });
  expect((chooseBibFor(rows.slice(0, 5), "main.tex", null) as { paths: string[] }).paths).toHaveLength(5);
  expect(chooseBibFor(rows.slice(0, 3), "Other/x.tex", null)).toMatchObject({ kind: "ask", paths: ["ATC26/refs.bib", "ATC26/software.bib", "HPCA26/refs.bib"] });
});

// ---- 4. only in the editor ----
test("isEditorPath", () => {
  expect(isEditorPath("/project/0123456789abcdef01234567")).toBe(true);
  expect(isEditorPath("/project/0123456789abcdef01234567/")).toBe(true);
  expect(isEditorPath("/project/0123456789abcdef01234567/file")).toBe(true);
  for (const p of ["/project", "/project/", "/", "/project/new", "/project/0123456789abcdef0123456", "/project/0123456789abcdef012345678", "/project/0123456789ABCDEF01234567", "/x/project/0123456789abcdef01234567"]) {
    expect(isEditorPath(p)).toBe(false);
  }
});

// ---- 6. Show more ----
const cand = (n: number, over: object = {}) => ({
  key: `k${n}`, title: `Paper ${n}`, authors: [], year: 2020, venue: "NSDI", ccf_tier: "A", tier: "ccf", doi: null,
  arxiv_id: null, url: null, cite_key: `c${n}`, verdict: "strong", evidence: { quote: "q", where: "a", url: null },
  score: 1, bibtex: `@a{c${n},}`, existing_bib_key: null, ...over,
});
const find = (n: number, over: object = {}) => ({
  sentence: "Raft is good.", request_id: "r", cite_command: "\\cite", cost: {}, degraded: [],
  slots: [{ id: "s1", anchor_text: "Raft", span: [0, 4], candidates: Array.from({ length: n }, (_, i) => cand(i + 1, over)), status: "found", page_suggestions: [] }],
}) as unknown as FindResult;

test("Show more: candidates beyond the first five are hidden until clicked, visible after", () => {
  const el = renderFind(document, find(8));
  document.body.append(el);
  const hidden = () => Array.from(el.querySelectorAll<HTMLElement>(".cand")).filter((c) => c.closest("[hidden]"));
  const rest = el.querySelector<HTMLElement>(".more-rest")!;
  expect(rest.hidden).toBe(true);
  expect(hidden().map((c) => c.querySelector(".title")!.textContent)).toEqual(["Paper 6", "Paper 7", "Paper 8"]);
  expect(el.querySelectorAll(".slot-body > .cand")).toHaveLength(5);
  revealMore(el.querySelector<HTMLElement>("[data-action=more]")!);
  expect(hidden()).toEqual([]);
  expect(el.querySelector(".more-rest")).toBeNull();
  expect(el.querySelectorAll(".slot-body > .cand")).toHaveLength(8);
});

// ---- 5. the saved state ----
const marks = { done: [{ block: "find", slot: "s1", cand: "c2", key: "c2", kind: "inserted" as const }, { block: "find", slot: "s1", cand: "c3", key: "c3", kind: "already" as const }], rejected: [{ block: "find", slot: "s1", cand: "c1" }] };
const savedFind = (over: object = {}) => ({ v: 1, at: 1_000, kind: "find", sentence: "Raft is good.", where: { filePath: "a.tex", scrollTop: 40 }, result: find(4), marks, ...over });

test("applyMarks: rejected candidates are removed, done ones become records (kind kept)", () => {
  const el = renderFind(document, find(4));
  el.dataset.block = "find";
  document.body.append(el);
  applyMarks(document, el.parentElement!, marks);
  const rows = Array.from(el.querySelectorAll<HTMLElement>(".cand"));
  expect(rows.map((r) => r.querySelector(".title")!.textContent)).toEqual(["Paper 4", "Paper 2", "Paper 3"]);
  expect(rows[1]!.querySelector(".done-line")!.textContent).toBe("✓ Inserted as \\cite{c2}");
  expect(rows[2]!.querySelector(".done-line")!.textContent).toBe("Already cited as \\cite{c3}");
  applyMarks(document, el.parentElement!, marks); // idempotent
  expect(el.querySelectorAll(".cand")).toHaveLength(3);
});

test("validSaved: shape, 12 hours, nothing else", () => {
  expect(validSaved(savedFind(), 1_000 + PANEL_TTL_MS - 1)).not.toBeNull();
  expect(validSaved(savedFind(), 1_000 + PANEL_TTL_MS + 1)).toBeNull();
  expect(validSaved(savedFind({ at: 5_000 }), 1_000)).toBeNull(); // from the future
  for (const bad of [null, "x", 3, {}, savedFind({ v: 2 }), savedFind({ kind: "other" }), savedFind({ result: null }), savedFind({ result: { slots: 3 } }),
    savedFind({ sentence: 3 }), savedFind({ marks: null }), savedFind({ where: null }), { v: 1, at: 1_000, kind: "scan", file: "a.tex", result: { issues: 1 }, finds: {}, marks }]) {
    expect(validSaved(bad, 1_001)).toBeNull();
  }
  const scanned = { v: 1, at: 1_000, kind: "scan", file: "a.tex", result: scan([issue("cite_not_found", [])]), finds: {}, marks };
  expect(validSaved(scanned, 1_001)).not.toBeNull();
});

test("createPersister: one save per 300 ms with the latest state; too large is not saved; clear cancels", async () => {
  vi.useFakeTimers();
  try {
    const sent: Req[] = [];
    const p = createPersister((r) => { sent.push(r); return Promise.resolve({ ok: true, data: null }); }, PID, () => 1_000);
    let n = 0;
    const get = () => savedFind({ sentence: `s${++n}` }) as never;
    p.schedule(get); p.schedule(get); p.schedule(get);
    expect(sent).toEqual([]);
    await vi.advanceTimersByTimeAsync(299);
    expect(sent).toEqual([]);
    await vi.advanceTimersByTimeAsync(2);
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ type: "panelsave", projectId: PID });
    expect(n).toBe(1); // the state is read when the timer fires
    p.schedule(get);
    await vi.advanceTimersByTimeAsync(300);
    expect(sent).toHaveLength(2);
    // too large: no save message with the state
    sent.length = 0;
    p.schedule(() => savedFind({ sentence: "x".repeat(PANEL_MAX_BYTES + 10) }) as never);
    await vi.advanceTimersByTimeAsync(400);
    expect(sent.filter((r) => r.type === "panelsave")).toEqual([]);
    // clear: drops a pending save and deletes the stored state
    sent.length = 0;
    p.schedule(get);
    p.clear();
    await vi.advanceTimersByTimeAsync(400);
    expect(sent).toEqual([{ type: "panelclear", projectId: PID }]);
  } finally { vi.useRealTimers(); }
});

function memStorage(withSession = true) {
  const data: Record<string, unknown> = {};
  const area = {
    get: async (keys: string[]) => Object.fromEntries(keys.filter((k) => k in data).map((k) => [k, data[k]])),
    set: async (items: Record<string, unknown>) => { Object.assign(data, items); },
    remove: async (keys: string[]) => { for (const k of keys) delete data[k]; },
  };
  return { data, area: withSession ? area : undefined };
}

test("the service worker keeps the panel under panel.v1.<project> in session storage, validated", async () => {
  const m = memStorage();
  const panels = createPanelStore(m.area, () => 1_500);
  const d = { client: {} as never, fetchZip: async () => new ArrayBuffer(0), baseUrl: "http://x", panels };
  expect(await handle({ type: "panelload", projectId: PID }, d)).toEqual({ ok: true, data: null });
  expect(await handle({ type: "panelsave", projectId: PID, state: savedFind() }, d)).toEqual({ ok: true, data: null });
  expect(Object.keys(m.data)).toEqual([`panel.v1.${PID}`]);
  const loaded = await handle({ type: "panelload", projectId: PID }, d);
  expect(loaded).toMatchObject({ ok: true, data: { kind: "find", sentence: "Raft is good." } });
  expect(await handle({ type: "panelload", projectId: "other" }, d)).toEqual({ ok: true, data: null });
  // too old on load: ignored
  const old = createPanelStore(m.area, () => 1_000 + PANEL_TTL_MS + 5);
  expect(await handle({ type: "panelload", projectId: PID }, { ...d, panels: old })).toEqual({ ok: true, data: null });
  // malformed
  for (const req of [
    { type: "panelsave", projectId: "", state: savedFind() }, { type: "panelsave", projectId: PID, state: "x" },
    { type: "panelsave", projectId: PID, state: { v: 1 } }, { type: "panelsave", projectId: PID, state: savedFind({ sentence: "x".repeat(PANEL_MAX_BYTES) }) },
    { type: "panelload", projectId: 5 }, { type: "panelclear", projectId: "x".repeat(101) },
  ] as unknown as Req[]) {
    expect(await handle(req, d)).toMatchObject({ ok: false });
  }
  expect(await handle({ type: "panelclear", projectId: PID }, d)).toEqual({ ok: true, data: null });
  expect(m.data).toEqual({});
});

test("no chrome.storage.session: nothing is saved and nothing breaks", async () => {
  const d = { client: {} as never, fetchZip: async () => new ArrayBuffer(0), baseUrl: "http://x", panels: createPanelStore(undefined) };
  expect(await handle({ type: "panelsave", projectId: PID, state: savedFind() }, d)).toEqual({ ok: true, data: null });
  expect(await handle({ type: "panelload", projectId: PID }, d)).toEqual({ ok: true, data: null });
  expect(await handle({ type: "panelclear", projectId: PID }, d)).toEqual({ ok: true, data: null });
  expect(await handle({ type: "panelload", projectId: PID }, { ...d, panels: undefined })).toEqual({ ok: true, data: null });
});

// ---- the content script, as a whole ----
const FIND = find(7, { existing_bib_key: "have" });
const SCAN = scan([
  { ...issue("cite_not_found", ["title: Raft"]), line: 2 },
  { ...issue("missing_citation", []), line: 4, sentence: "Paxos is old.", slots: find(2).slots },
]);
const TREE = `<ul role="tree"><li role="treeitem" aria-label="main.tex" aria-selected="true"><div class="entity" data-file-type="doc"></div></li></ul>`;

let store: Map<string, unknown>;
let sent: Req[];
let listener: (m: unknown, s: unknown, r: (x: unknown) => void) => void;
let results: { find: unknown; scan: unknown };

async function boot(path = `/project/${PID}`) {
  sent = [];
  (Range.prototype as any).getBoundingClientRect ??= () => ({ top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0 });
  history.replaceState(null, "", path);
  document.documentElement.querySelectorAll("#citescout-host").forEach((h) => h.remove());
  document.body.innerHTML = TREE + `<div class="cm-content" contenteditable="true"><div class="cm-line">Raft is a consensus algorithm.</div></div>`;
  withExec();
  (globalThis as any).__CS_E2E__ = true;
  const send = vi.fn(async (req: Req) => {
    sent.push(req);
    switch (req.type) {
      case "bibprefs": return { ok: true, data: { remembered: null } };
      case "health": return { ok: true, data: { version: "x", mode: "slots", cost: {} } };
      case "find": return { ok: true, data: { jobId: "jf" } };
      case "scan": return { ok: true, data: { jobId: "js" } };
      case "job": return { ok: true, data: { status: "done", result: req.jobId === "jf" ? results.find : results.scan } };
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
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));
async function until(f: () => unknown) { await vi.waitFor(() => { if (!f()) throw new Error("not yet"); }, { timeout: 2000, interval: 10 }); }
const saves = () => sent.filter((r) => r.type === "panelsave");

beforeEach(() => { store = new Map(); sent = []; results = { find: FIND, scan: SCAN }; });
afterEach(() => { delete (globalThis as any).chrome; });

test("content: on the project list and other pages nothing is added to the page", async () => {
  for (const path of ["/project", "/", "/project/new"]) {
    await boot(path);
    await tick(20);
    expect(document.getElementById("citescout-host")).toBeNull();
  }
});

test("content: a find is saved after 300 ms; reload: closed panel, badge, the result and its markers are back; close deletes it", async () => {
  await boot();
  await until(() => shadow());
  listener({ type: "find-selection", text: "Raft is a consensus algorithm." }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  expect(q(".cand .title")).toBeTruthy();
  // reject Paper 1, insert Paper 2 (it already has a key in the .bib: only the cite is placed)
  q('.cand button.reject').click();
  await until(() => q(".cand").textContent!.includes("Paper 2"));
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => q(".cand.done"));
  expect(q(".cand.done .done-line").textContent).toContain("Inserted as \\cite{have}");
  await until(() => store.get(PID) && (store.get(PID) as any).marks.done.length === 1);
  const first = saves().length;
  expect(first).toBeLessThanOrEqual(2);
  const s = store.get(PID) as any;
  expect(s).toMatchObject({ v: 1, kind: "find", sentence: "Raft is a consensus algorithm.", marks: { rejected: [{ block: "find", slot: "s1", cand: "c1" }] } });
  expect(JSON.stringify(s)).not.toMatch(/token|serverUrl/i);
  expect(Object.keys(s).sort()).toEqual(["at", "kind", "marks", "result", "sentence", "v", "where"]);

  // reload
  await boot();
  await until(() => shadow() && sent.some((r) => r.type === "panelload"));
  await tick(20);
  expect(shadow()!.querySelector(".panel")).toBeNull(); // stays closed
  await until(() => !q(".launcher .badge").hidden);
  q(".launcher").click();
  await until(() => shadow()!.querySelector(".cs-find"));
  const titles = Array.from(shadow()!.querySelectorAll(".cand .title")).map((t) => t.textContent);
  expect(titles).not.toContain("Paper 1");
  expect(shadow()!.querySelectorAll(".cand.done")).toHaveLength(1);
  expect(q(".cand.done .done-line").textContent).toBe("✓ Inserted as \\cite{have}");
  expect(q(".more-rest").hidden).toBe(true);
  // Insert from the restored block works (the sentence is located by its text)
  const before = rendered();
  q('.cand:not(.done) button.primary[data-action="insert"]').click();
  await until(() => rendered() !== before);
  expect(rendered()).toContain("~\\cite{have}");
  // close deletes the saved state
  q("button.x").click();
  await until(() => !store.has(PID));
  await boot();
  await until(() => sent.some((r) => r.type === "panelload"));
  await tick(20);
  expect(q(".launcher .badge").hidden).toBe(true);
  q(".launcher").click();
  await until(() => q(".empty"));
});

test("content: a scan, with a card's own find inside, comes back after a reload", async () => {
  await boot();
  await until(() => shadow());
  listener({ type: "toggle-panel" }, { id: "me" }, () => {});
  await until(() => q(".panel"));
  q("button.scan").click();
  await until(() => q(".confirm button.primary"));
  q(".confirm button.primary").click();
  await until(() => q(".cs-scan"));
  expect(q(".issue .chip").textContent).toBe("Reference not found");
  await until(() => (store.get(PID) as any)?.kind === "scan");
  await boot();
  await until(() => sent.some((r) => r.type === "panelload"));
  await until(() => !q(".launcher .badge").hidden);
  q(".launcher").click();
  await until(() => q(".cs-scan"));
  expect(q(".scanned").textContent).toBe("Scan of main.tex");
  expect(shadow()!.querySelectorAll(".issue")).toHaveLength(2);
  expect(shadow()!.querySelectorAll(".issue .suggest .cand").length).toBeGreaterThan(0);
});

test("content: an expired or malformed saved state is ignored", async () => {
  store.set(PID, savedFind({ at: Date.now() - PANEL_TTL_MS - 1000 }));
  await boot();
  await until(() => sent.some((r) => r.type === "panelload"));
  await tick(20);
  expect(q(".launcher .badge").hidden).toBe(true);
  store.set(PID, { v: 1, nonsense: true });
  await boot();
  await until(() => sent.some((r) => r.type === "panelload"));
  await tick(20);
  expect(q(".launcher .badge").hidden).toBe(true);
});
