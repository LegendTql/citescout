// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://www.overleaf.com/project/0123456789abcdef01234567"}
import { test, expect, vi, beforeEach, afterEach } from "vitest";
import { ApiError, type FindResult, type ScanResult } from "@citescout/shared";
import { fake, A, AB, SENT } from "./fakeol";
import { handle, type Req } from "../src/core/protocol";
import { goInsert, type InsertJob } from "../src/core/goto";
import { SentenceTrack } from "../src/core/place";

const PID = "0123456789abcdef01234567";
const BIBTEX = "@inproceedings{sears2012blsm,\n  title={bLSM}\n}";
const cand = (n: number, over: object = {}) => ({
  key: `k${n}`, title: `Paper ${n}`, authors: [], year: 2020, venue: "NSDI", ccf_tier: "A", tier: "ccf", doi: null,
  arxiv_id: null, url: null, cite_key: n === 1 ? "sears2012blsm" : `c${n}`, verdict: "strong", evidence: { quote: "q", where: "a", url: null },
  score: 1, bibtex: n === 1 ? BIBTEX : `@a{c${n},}`, existing_bib_key: null, ...over,
});
const FIND = (over: object = {}) => ({
  sentence: SENT, request_id: "r", cite_command: "\\cite", cost: {}, degraded: [],
  slots: [{ id: "s1", anchor_text: "Raft", span: [7, 11], candidates: [cand(1, over), cand(2, over)], status: "found", page_suggestions: [] }],
}) as unknown as FindResult;
const SCAN = {
  issues: [{ file: A, line: 21, section: "", sentence: SENT, kind: "missing_citation", cite_key: null, details: [], slots: [] }],
  summary: {}, notes: [], cost: {},
} as unknown as ScanResult;

let sent: Req[];
let listener: (m: unknown, s: unknown, r: (x: unknown) => void) => void;
let ol: ReturnType<typeof fake>;
let findResult: FindResult;

async function boot() {
  sent = [];
  (Range.prototype as any).getBoundingClientRect ??= () => ({ top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0 });
  document.documentElement.querySelectorAll("#citescout-host").forEach((h) => h.remove());
  ol = fake({ open: A });
  (globalThis as any).__CS_E2E__ = true;
  const send = vi.fn(async (req: Req) => {
    sent.push(req);
    switch (req.type) {
      case "bibprefs": return { ok: true, data: { remembered: null } };
      case "health": return { ok: true, data: { version: "x", mode: "slots", cost: {} } };
      case "find": return { ok: true, data: { jobId: "jf" } };
      case "scan": return { ok: true, data: { jobId: "js" } };
      case "job": return { ok: true, data: { status: "done", result: req.jobId === "jf" ? findResult : SCAN } };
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

beforeEach(() => { findResult = FIND(); });
afterEach(() => { shadow()?.querySelector<HTMLElement>("button.x")?.click(); document.getElementById("citescout-host")?.remove(); delete (globalThis as any).chrome; });

test("a find from the selection carries the open file's project path", async () => {
  await boot();
  await until(() => shadow());
  listener({ type: "find-selection", text: SENT }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  expect(sent.find((r) => r.type === "find")).toMatchObject({ type: "find", sentence: SENT, projectId: PID, file: A });
});

test("Find citations on a scan card carries the scanned file's path", async () => {
  await boot();
  await until(() => shadow());
  listener({ type: "toggle-panel" }, { id: "me" }, () => {});
  await until(() => q(".panel"));
  q("button.scan").click();
  await until(() => q(".confirm button.primary"));
  q(".confirm button.primary").click();
  await until(() => q(".cs-scan"));
  expect(sent.find((r) => r.type === "scan")).toMatchObject({ only: A });
  q("[data-action=find-issue]").click();
  await until(() => sent.some((r) => r.type === "find"));
  expect(sent.find((r) => r.type === "find")).toMatchObject({ sentence: SENT, file: A });
});

test("existing_bib_key: Insert places that key, adds no entry (even when it equals the BibTeX key) and says so once", async () => {
  findResult = FIND({ existing_bib_key: "sears2012blsm" });
  await boot();
  await until(() => shadow());
  listener({ type: "find-selection", text: SENT }, { id: "me" }, () => {});
  await until(() => q(".cs-find"));
  q('.cand button.primary[data-action="insert"]').click();
  await until(() => q(".cand.done"));
  await tick(100);
  expect(ol.files[A]!.join("\n")).toContain("~\\cite{sears2012blsm}");
  expect(ol.files[AB]!.join("\n")).not.toContain("sears2012blsm");
  const own = toasts().filter((t) => /\.bib/.test(t!) && !/^The /.test(t!));
  expect(own).toEqual(["\\cite{sears2012blsm} is already in this paper's .bib; no entry was added."]);
});

test("goInsert without an entry says 'this paper's .bib'", async () => {
  const f = fake({ open: A });
  const seen: string[] = [];
  const job: InsertJob = {
    track: new SentenceTrack(SENT, false), span: [7, 11], key: "k1", bibtex: null, bibKey: "k1",
    where: { filePath: A, scrollTop: null, line: 21 }, chosen: null, projectId: PID,
  } as unknown as InsertJob;
  const ui = { status: () => {}, toast: (m: string) => seen.push(m), copy: async () => true, needBib: () => {} };
  await goInsert(document, job, ui, { done: new Set(), mac: false, waitMs: 5 } as never);
  void f;
  expect(seen.filter((m) => /\.bib/.test(m))).toEqual(["\\cite{k1} is already in this paper's .bib; no entry was added."]);
  expect(seen.some((m) => /project's/.test(m))).toBe(false);
});

test("protocol: the find request carries file; an old server's error shows its own message", async () => {
  const client = { uploadProject: vi.fn(async () => ({ project_id: "P1" })), startFind: vi.fn(async () => "J1") };
  const d = { client: client as any, fetchZip: async () => new ArrayBuffer(4), baseUrl: "http://127.0.0.1:47321" };
  await handle({ type: "find", sentence: "s", projectId: PID, file: A }, d);
  expect(client.startFind).toHaveBeenLastCalledWith({ paper: "overleaf:0123456789abcdef01234567", sentence: "s", project_id: "P1", file: A });
  client.startFind.mockImplementationOnce(async () => { throw new ApiError("bad_request", "file: unknown field", 400); });
  const r = await handle({ type: "find", sentence: "s", projectId: PID, file: A }, d);
  expect(r).toMatchObject({ ok: false });
  expect((r as { message: string }).message).toContain("file: unknown field");
});
