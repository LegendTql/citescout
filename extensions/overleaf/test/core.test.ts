// @vitest-environment jsdom
import { prefFields, normalizePreset, normalizeOrder } from "../src/config";
import { test, expect, vi } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { ApiError, JobFailed, ServerDown, type FindResult, type ScanResult } from "@citescout/shared";
import { projectIdFromUrl, zipUrl, selectedEditorText, insertAtCursor, activeFileName, saveSelection, restoreSelection, rangeText } from "../src/core/editor";
import { DEFAULT_MODE, normalizeMode, validServerUrl } from "../src/config";
import { caretBackLength, scanCost, trailingStopLength } from "../src/core/text";
import { handle, type Req, type Res } from "../src/core/protocol";
import { runJob } from "../src/core/jobs";
import { renderFind, renderScan, renderError } from "../src/core/render";

const fixture = readFileSync(resolve(__dirname, "fixtures/cm6.html"), "utf8");
const load = () => { document.body.innerHTML = fixture; return document; };
const ID = "0123456789abcdef01234567";

test("projectIdFromUrl", () => {
  expect(projectIdFromUrl(`https://www.overleaf.com/project/${ID}`)).toBe(ID);
  expect(projectIdFromUrl(`https://www.overleaf.com/project/${ID}/`)).toBe(ID);
  expect(projectIdFromUrl("https://www.overleaf.com/project")).toBeNull();
  expect(projectIdFromUrl("https://www.overleaf.com/project/xyz")).toBeNull();
  expect(projectIdFromUrl("nonsense")).toBeNull();
  expect(zipUrl(ID)).toBe(`https://www.overleaf.com/project/${ID}/download/zip`);
});

function select(node: Node, a: number, node2: Node, b: number) {
  const r = document.createRange();
  r.setStart(node, a); r.setEnd(node2, b);
  const s = document.getSelection()!;
  s.removeAllRanges(); s.addRange(r);
}

test("selectedEditorText only inside .cm-content, joins lines", () => {
  const d = load();
  const lines = d.querySelectorAll(".cm-line");
  select(lines[1]!.firstChild!, 0, lines[2]!.firstChild!, 4);
  expect(selectedEditorText(d)).toBe("Transformers scale well.\nThey");
  select(lines[1]!.firstChild!, 0, lines[1]!.firstChild!, 12);
  expect(selectedEditorText(d)).toBe("Transformers");
  select(d.querySelector(".outside")!.firstChild!, 0, d.querySelector(".outside")!.firstChild!, 7);
  expect(selectedEditorText(d)).toBeNull();
  select(lines[1]!.firstChild!, 3, d.querySelector(".outside")!.firstChild!, 3);
  expect(selectedEditorText(d)).toBeNull();
  d.getSelection()!.removeAllRanges();
  expect(selectedEditorText(d)).toBeNull();
});

test("insertAtCursor returns false when editor not focused", () => {
  const d = load();
  const exec = vi.fn(() => true);
  (d as any).execCommand = exec;
  expect(insertAtCursor(d, "x")).toBe(false);
  expect(exec).not.toHaveBeenCalled();
  (d.querySelector(".cm-content") as HTMLElement).focus();
  expect(insertAtCursor(d, "\\cite{a}")).toBe(true);
  expect(exec).toHaveBeenCalledWith("insertText", false, "\\cite{a}");
  (d as any).execCommand = vi.fn(() => false);
  expect(insertAtCursor(d, "y")).toBe(false);
});

test("activeFileName", () => {
  const d = load();
  expect(activeFileName(d)).toBe("sections/intro.tex");
  d.querySelector(".selected")!.remove();
  expect(activeFileName(d)).toBeNull();
});

function deps() {
  const client = {
    uploadProject: vi.fn(async () => ({ project_id: "P1" })),
    startFind: vi.fn(async () => "J1"),
    startScan: vi.fn(async () => "J2"),
    jobStatus: vi.fn(async (): Promise<any> => ({ job_id: "J1", kind: "find", status: "running", progress: null })),
    cancelJob: vi.fn(async () => true),
    feedback: vi.fn(async () => undefined),
    health: vi.fn(async () => ({ ok: true })),
  };
  const fetchZip = vi.fn(async () => new ArrayBuffer(4));
  return { client, fetchZip, d: { client: client as any, fetchZip, baseUrl: "http://127.0.0.1:47321" } };
}

test("handle(find) uploads zip once and reuses project id", async () => {
  const { client, fetchZip, d } = deps();
  const req = { type: "find", sentence: "s", projectId: ID } as const;
  expect(await handle(req, d)).toEqual({ ok: true, data: { jobId: "J1" } });
  await handle(req, d);
  expect(fetchZip).toHaveBeenCalledTimes(1);
  expect(client.uploadProject).toHaveBeenCalledTimes(1);
  expect(client.startFind).toHaveBeenLastCalledWith({ paper: "overleaf:0123456789abcdef01234567", sentence: "s", project_id: "P1" });
  const r = await handle({ type: "find", sentence: "s", projectId: null }, d);
  expect(r.ok).toBe(true);
  expect(client.startFind).toHaveBeenLastCalledWith({ sentence: "s" });
  expect(client.uploadProject).toHaveBeenCalledTimes(1);
});

test("handle(find) re-uploads after 10 minutes", async () => {
  vi.useFakeTimers();
  try {
    const { client, d } = deps();
    const req = { type: "find", sentence: "s", projectId: "ffffffffffffffffffffffff" } as const;
    await handle(req, d);
    vi.advanceTimersByTime(10 * 60_000 + 1);
    await handle(req, d);
    expect(client.uploadProject).toHaveBeenCalledTimes(2);
  } finally { vi.useRealTimers(); }
});

test("handle(scan) always re-uploads", async () => {
  const { client, d } = deps();
  const req = { type: "scan", projectId: "aaaaaaaaaaaaaaaaaaaaaaaa", maxClaims: 3, maxAudit: 7 } as const;
  expect(await handle(req, d)).toEqual({ ok: true, data: { jobId: "J2" } });
  await handle(req, d);
  expect(client.uploadProject).toHaveBeenCalledTimes(2);
  expect(client.startScan).toHaveBeenLastCalledWith({ paper: "overleaf:aaaaaaaaaaaaaaaaaaaaaaaa", project_id: "P1", max_claims: 3, max_audit: 7 });
});

test("handle health and feedback", async () => {
  const { client, d } = deps();
  expect(await handle({ type: "health" }, d)).toEqual({ ok: true, data: { ok: true } });
  const fb = { request_id: "r" } as any;
  expect((await handle({ type: "feedback", fb }, d)).ok).toBe(true);
  expect(client.feedback).toHaveBeenCalledWith(fb);
});

test("handle maps ServerDown to the shared message", async () => {
  const { client, d } = deps();
  client.health.mockRejectedValueOnce(new ServerDown());
  expect(await handle({ type: "health" }, d)).toEqual({
    ok: false,
    message: "CiteScout server not reachable at http://127.0.0.1:47321 — run `citescout serve`.",
  });
  client.health.mockRejectedValueOnce(new (await import("@citescout/shared")).Unauthorized());
  const r = await handle({ type: "health" }, d);
  expect(r.ok === false && r.message).toContain("options page");
});

const cand = (over: object = {}) => ({
  key: "k", title: "<img src=x onerror=alert(1)>", authors: [], year: 2020, venue: "NeurIPS",
  ccf_tier: "A", tier: "ccf", doi: null, arxiv_id: null, url: "https://e.com/p", cite_key: "vaswani17",
  verdict: "supports", evidence: { quote: "<b>q</b>", where: "abstract", url: null },
  score: 1, bibtex: "", existing_bib_key: null, ...over,
});
const findRes = (slots: unknown[], sentence = "x") =>
  ({ sentence, slots, request_id: "r", cite_command: "\\cite", cost: {}, degraded: [] }) as unknown as FindResult;

test("renderFind zero slots message", () => {
  const el = renderFind(document, findRes([]));
  expect(el.textContent).toContain("No citation needed or found for this text.");
});

test("renderFind astral anchor highlighted; no innerHTML injection", () => {
  const sentence = "A 😀 claim here";
  const slot = { id: "s1", anchor_text: "😀 claim", candidates: [cand()], status: "ok" };
  const el = renderFind(document, findRes([slot], sentence));
  const mark = el.querySelector("mark")!;
  expect(mark.textContent).toBe("😀 claim");
  expect(el.querySelector(".sentence")!.textContent).toBe(sentence);
  expect(el.querySelector("img")).toBeNull();
  expect(el.querySelector("b")).toBeNull();
  expect(el.textContent).toContain("<img src=x onerror=alert(1)>");
  const a = el.querySelector("a")!;
  expect(a.getAttribute("href")).toBe("https://e.com/p");
  const btn = el.querySelector("button[data-action=insert]") as HTMLElement;
  expect(btn.dataset.slot).toBe("s1");
  expect(btn.dataset.key).toBe("vaswani17");
  expect(el.querySelector("button[data-action=reject]")).not.toBeNull();
  expect(el.textContent).toContain("CCF A");
});

test("renderFind unsafe url gives no link; no-candidate slot shows status", () => {
  const el = renderFind(document, findRes([
    { id: "s1", anchor_text: "", candidates: [cand({ url: "javascript:alert(1)" })], status: "ok" },
    { id: "s2", anchor_text: "zzz", candidates: [], status: "no_evidence" },
  ]));
  expect(el.querySelector("a")).toBeNull();
  expect(el.querySelector("mark")).toBeNull();
  expect(el.textContent).toContain("no evidence");
});

test("renderScan renders cards (details in more.test.ts); text of an issue is never parsed as HTML", () => {
  const r = { issues: [
    { file: "a.tex", line: 12, kind: "cite_unsupported", sentence: "<i>S</i> one", cite_key: "k", details: [], slots: [] },
    { file: "b.tex", line: 3, kind: "missing_citation", sentence: "S two", details: [], slots: [] },
  ], summary: {}, notes: [], cost: {} } as unknown as ScanResult;
  const el = renderScan(document, r, "a.tex");
  expect(el.querySelectorAll(".issue").length).toBe(2);
  expect(el.querySelector(".issue-sentence")!.textContent).toBe("<i>S</i> one");
  expect(el.querySelector("i")).toBeNull();
  expect(renderScan(document, { issues: [], summary: {}, notes: [] } as unknown as ScanResult, "a.tex").textContent).toContain("No problems found in a.tex.");
});

test("renderError", () => {
  const el = renderError(document, "<b>bad</b>");
  expect(el.textContent).toBe("<b>bad</b>");
  expect(el.querySelector("b")).toBeNull();
});

test("handle(find) drops a cached project id the server no longer knows and retries once", async () => {
  const { client, fetchZip, d } = deps();
  const req = { type: "find", sentence: "s", projectId: "bbbbbbbbbbbbbbbbbbbbbbbb" } as const;
  await handle(req, d);
  client.uploadProject.mockImplementationOnce(async () => ({ project_id: "P2" }));
  client.startFind.mockImplementationOnce(async () => { throw new ApiError("unknown_project", "gone", 404); });
  const r = await handle(req, d);
  expect(r.ok).toBe(true);
  expect(fetchZip).toHaveBeenCalledTimes(2);
  expect(client.startFind).toHaveBeenLastCalledWith({ paper: "overleaf:bbbbbbbbbbbbbbbbbbbbbbbb", sentence: "s", project_id: "P2" });
  // a second unknown_project is reported, not retried forever
  client.startFind.mockImplementation(async () => { throw new ApiError("unknown_project", "gone", 404); });
  const r2 = await handle(req, d);
  expect(r2.ok).toBe(false);
  expect(fetchZip).toHaveBeenCalledTimes(3);
});

test("selectedEditorText trims a trailing newline from a triple-click selection", () => {
  const d = load();
  const lines = d.querySelectorAll(".cm-line");
  select(lines[1]!.firstChild!, 0, lines[2]!, 0);
  expect(selectedEditorText(d)).toBe("Transformers scale well.");
});

test("scanCost and cursor restore helpers", () => {
  expect(scanCost({ per_claim_usd: 0.05, per_audit_usd: 0.01 } as any, 20, 50).toFixed(2)).toBe("1.50");
  const d = load();
  const content = d.querySelector(".cm-content") as HTMLElement;
  const line = d.querySelectorAll(".cm-line")[1]!;
  select(line.firstChild!, 2, line.firstChild!, 2);
  const saved = saveSelection(d)!;
  d.getSelection()!.removeAllRanges();
  restoreSelection(d, saved);
  expect(d.getSelection()!.rangeCount).toBe(1);
  expect(d.getSelection()!.getRangeAt(0).startOffset).toBe(2);
  // Focus was lost; restore must put focus and caret back before insertAtCursor runs.
  content.blur();
  d.getSelection()!.removeAllRanges();
  let at: { node: Node; offset: number } | null = null;
  (d as any).execCommand = vi.fn(() => {
    const r = d.getSelection()!.getRangeAt(0);
    at = { node: r.startContainer, offset: r.startOffset };
    return true;
  });
  expect(insertAtCursor(d, "x")).toBe(false);
  restoreSelection(d, saved);
  expect(d.activeElement).toBe(content);
  expect(insertAtCursor(d, "~\\cite{a}")).toBe(true);
  expect(at!.node).toBe(line.firstChild);
  expect(at!.offset).toBe(2);
});

test("trailingStopLength", () => {
  expect(trailingStopLength("It works well.")).toBe(1);
  expect(trailingStopLength("Does it?  ")).toBe(1);
  expect(trailingStopLength('He said "stop."')).toBe(2);
  expect(trailingStopLength("No stop")).toBe(0);
  expect(trailingStopLength("e.g")).toBe(0);
});

test("validServerUrl accepts only http://127.0.0.1", () => {
  expect(validServerUrl("http://127.0.0.1:47321")).toBe(true);
  expect(validServerUrl("http://localhost:47321")).toBe(false);
  expect(validServerUrl("https://127.0.0.1:47321")).toBe(false);
  expect(validServerUrl("http://example.com")).toBe(false);
  expect(validServerUrl("nonsense")).toBe(false);
});

// --- final review fixes --------------------------------------------------------

test("caretBackLength moves back over trailing whitespace, then before the stop", () => {
  expect(caretBackLength("It works well.")).toBe(1);
  expect(caretBackLength("It works well. ")).toBe(2);
  expect(caretBackLength("Does it?  ")).toBe(3);
  expect(caretBackLength("fast.\n")).toBe(2);
  expect(caretBackLength('He said "stop." \n')).toBe(4);
  expect(caretBackLength("No stop ")).toBe(1);
  expect(caretBackLength("No stop")).toBe(0);
});

test("rangeText keeps the triple-click line break that selectedEditorText trims", () => {
  const d = load();
  const lines = d.querySelectorAll(".cm-line");
  select(lines[1]!.firstChild!, 0, lines[2]!, 0);
  const r = d.getSelection()!.getRangeAt(0);
  expect(rangeText(r)).toBe("Transformers scale well.\n");
  expect(caretBackLength(rangeText(r)!)).toBe(2);
  select(lines[1]!.firstChild!, 0, lines[1]!.firstChild!, 12);
  expect(rangeText(d.getSelection()!.getRangeAt(0))).toBe("Transformers");
  select(d.querySelector(".outside")!.firstChild!, 0, d.querySelector(".outside")!.firstChild!, 7);
  expect(rangeText(d.getSelection()!.getRangeAt(0))).toBeNull();
});

test("handle(job) is one status request; failed/cancelled are final", async () => {
  const { client, d } = deps();
  client.jobStatus.mockResolvedValueOnce({ job_id: "J1", kind: "find", status: "running", progress: { stage: "s", done: 1, total: 3 } });
  expect(await handle({ type: "job", jobId: "J1" }, d)).toEqual({
    ok: true, data: { status: "running", progress: { stage: "s", done: 1, total: 3 } },
  });
  expect(client.jobStatus).toHaveBeenCalledTimes(1);
  expect(client.jobStatus).toHaveBeenLastCalledWith("J1");
  client.jobStatus.mockResolvedValueOnce({ job_id: "J1", kind: "find", status: "done", result: { slots: [] } });
  expect(await handle({ type: "job", jobId: "J1" }, d)).toEqual({ ok: true, data: { status: "done", result: { slots: [] } } });
  client.jobStatus.mockResolvedValueOnce({ job_id: "J1", kind: "scan", status: "failed", error: { code: "over_cap", message: "x" } });
  const f = await handle({ type: "job", jobId: "J1" }, d);
  expect(f).toEqual({ ok: false, final: true, message: expect.stringContaining("paid-call cap") });
  client.jobStatus.mockResolvedValueOnce({ job_id: "J1", kind: "scan", status: "cancelled" });
  expect(await handle({ type: "job", jobId: "J1" }, d)).toEqual({ ok: false, final: true, message: "CiteScout: cancelled." });
  client.jobStatus.mockRejectedValueOnce(new ServerDown());
  const down = await handle({ type: "job", jobId: "J1" }, d);
  expect(down.ok).toBe(false);
  expect((down as any).final).toBeUndefined();
});

test("handle(cancel) sends one DELETE", async () => {
  const { client, d } = deps();
  expect(await handle({ type: "cancel", jobId: "J9" }, d)).toEqual({ ok: true, data: true });
  expect(client.cancelJob).toHaveBeenCalledWith("J9");
});

function fakeSend(script: (req: Req) => Res | undefined) {
  const sent: Req[] = [];
  const send = async (req: Req): Promise<Res> => {
    sent.push(req);
    return script(req) ?? { ok: true, data: null };
  };
  return { send, sent };
}

const opts = (o: Partial<Parameters<typeof runJob>[2]> = {}) => ({
  onProgress: () => {}, cancelled: () => false, sleep: async () => {}, ...o,
});

test("runJob: start, poll with short messages, report progress, return the result", async () => {
  let polls = 0;
  const { send, sent } = fakeSend((req) => {
    if (req.type === "scan") return { ok: true, data: { jobId: "J" } };
    if (req.type === "job") {
      polls++;
      if (polls < 3) return { ok: true, data: { status: "running", progress: { stage: "audit", done: polls, total: 3 } } };
      return { ok: true, data: { status: "done", result: { issues: [] } } };
    }
    return undefined;
  });
  const seen: unknown[] = [];
  const start: Req = { type: "scan", projectId: "p", maxClaims: 1, maxAudit: 1 };
  const r = await runJob(send, start, opts({ onProgress: (p) => seen.push(p) }));
  expect(r).toEqual({ ok: true, data: { issues: [] } });
  expect(sent.map((x) => x.type)).toEqual(["scan", "job", "job", "job"]);
  expect(sent.every((x) => x.type !== "job" || (x as any).jobId === "J")).toBe(true);
  expect(seen).toEqual([{ stage: "audit", done: 1, total: 3 }, { stage: "audit", done: 2, total: 3 }]);
});

test("runJob: an early result is handed over once while the job still runs", async () => {
  let polls = 0;
  const { send } = fakeSend((req) => {
    if (req.type === "find") return { ok: true, data: { jobId: "J" } };
    if (req.type === "job") {
      polls++;
      if (polls < 3) return { ok: true, data: { status: "running", partial: { request_id: "r", slots: [{ refining: true }] } } };
      return { ok: true, data: { status: "done", result: { request_id: "r", slots: [{ refining: false }] } } };
    }
    return undefined;
  });
  const early: unknown[] = [];
  const r = await runJob(send, { type: "find", sentence: "s", projectId: null }, opts({ onPartial: (d) => early.push(d) }));
  expect(early).toEqual([{ request_id: "r", slots: [{ refining: true }] }]);
  expect(r).toEqual({ ok: true, data: { request_id: "r", slots: [{ refining: false }] } });
});

test("runJob: a failed start is returned as is, nothing to cancel", async () => {
  const { send, sent } = fakeSend(() => ({ ok: false, message: "busy" }));
  expect(await runJob(send, { type: "find", sentence: "s", projectId: null }, opts())).toEqual({ ok: false, message: "busy" });
  expect(sent.length).toBe(1);
});

test("runJob: Cancel sends a cancel for the job", async () => {
  let cancel = false;
  const { send, sent } = fakeSend((req) => {
    if (req.type === "find") return { ok: true, data: { jobId: "J" } };
    if (req.type === "job") { cancel = true; return { ok: true, data: { status: "running" } }; }
    return undefined;
  });
  const r = await runJob(send, { type: "find", sentence: "s", projectId: null }, opts({ cancelled: () => cancel }));
  expect(r).toEqual({ ok: false, message: "Cancelled." });
  expect(sent.at(-1)).toEqual({ type: "cancel", jobId: "J" });
});

test("runJob: a lost poll (not a final state) cancels the job; a failed job does not", async () => {
  const lost = fakeSend((req) =>
    req.type === "find" ? { ok: true, data: { jobId: "J" } } :
    req.type === "job" ? { ok: false, message: "not reachable" } : undefined);
  expect(await runJob(lost.send, { type: "find", sentence: "s", projectId: null }, opts())).toEqual({ ok: false, message: "not reachable" });
  expect(lost.sent.at(-1)).toEqual({ type: "cancel", jobId: "J" });
  const failed = fakeSend((req) =>
    req.type === "find" ? { ok: true, data: { jobId: "J" } } :
    req.type === "job" ? { ok: false, final: true, message: "over cap" } : undefined);
  expect((await runJob(failed.send, { type: "find", sentence: "s", projectId: null }, opts())).ok).toBe(false);
  expect(failed.sent.some((x) => x.type === "cancel")).toBe(false);
});

test("runJob reports the job id so the page can cancel it on unload", async () => {
  const { send } = fakeSend((req) =>
    req.type === "find" ? { ok: true, data: { jobId: "J" } } :
    req.type === "job" ? { ok: true, data: { status: "done", result: 1 } } : undefined);
  const ids: (string | null)[] = [];
  await runJob(send, { type: "find", sentence: "s", projectId: null }, opts({ onJob: (id) => ids.push(id) }));
  expect(ids).toEqual(["J", null]);
});

test("Overleaf uses the shared validServerUrl", async () => {
  const shared = await import("@citescout/shared");
  expect(validServerUrl).toBe(shared.validServerUrl);
});

const pslot = (o: Record<string, unknown>) =>
  ({ id: "s1", anchor_text: "", candidates: [], notes: [], page_suggestions: [], ...o });

test("renderFind reuse_existing shows Insert \\cite button with the existing key", () => {
  const el = renderFind(document, findRes([pslot({ status: "reuse_existing", notes: ["existing key: raft14"] })]));
  expect(el.textContent).toContain("Already in your bibliography: \\cite{raft14}");
  const b = el.querySelector("button[data-action=reuse]") as HTMLElement;
  expect(b.dataset.key).toBe("raft14");
  expect(b.dataset.slot).toBe("s1");
  expect(b.textContent).toBe("Insert \\cite{raft14}");
});

test("renderFind author_must_supply has text and no buttons", () => {
  const el = renderFind(document, findRes([pslot({ status: "author_must_supply", property: "our setup" })]));
  expect(el.textContent).toContain("Only you can supply this: our setup");
  expect(el.querySelector(".slot-body button")).toBeNull(); // only the card header is a button
});

test("renderFind page suggestions: safe links only, Copy BibTeX", () => {
  const el = renderFind(document, findRes([pslot({ status: "needs_non_paper_source", page_suggestions: [
    { title: "Good", url: "https://x.org/a", raw_reference: "r", times_cited: 3, bibtex: "@misc{a}" },
    { title: "Evil", url: "javascript:alert(1)", raw_reference: "r", times_cited: 1, bibtex: "@misc{b}" },
  ] })]));
  const links = Array.from(el.querySelectorAll("a")).map((a) => a.getAttribute("href"));
  expect(links).toEqual(["https://x.org/a"]);
  expect(el.textContent).toContain("Evil");
  const bs = Array.from(el.querySelectorAll("button[data-action=copybib]")) as HTMLElement[];
  expect(bs.map((b) => b.dataset.key)).toEqual(["0", "1"]);
  expect(el.querySelector("button[data-action=insert]")).toBeNull();
});

test("renderFind candidate tags", () => {
  const el = renderFind(document, findRes([pslot({ status: "found", candidates: [
    cand({ identity: "verified", property_confirmed: false })] })]));
  expect(el.textContent).toContain("identity verified");
  expect(el.textContent).toContain("not confirmed from the abstract");
});

test("the Overleaf mode defaults to auto; invalid values fall back to it", () => {
  expect(DEFAULT_MODE).toBe("auto");
  expect(normalizeMode(undefined)).toBe("auto");
  expect(normalizeMode("nonsense")).toBe("auto");
  for (const m of ["auto", "pipeline", "agent", "slots"]) expect(normalizeMode(m)).toBe(m);
  const html = readFileSync(resolve(__dirname, "../src/options.html"), "utf8");
  expect(html).toMatch(/<option value="auto">auto \(default/);
  expect(html).not.toMatch(/pipeline \(default\)/);
});

test("handle(find/scan) pass the configured mode", async () => {
  const { client, d } = deps();
  (client as any).startFind = vi.fn(async () => "J1");
  (client as any).startScan = vi.fn(async () => "J2");
  await handle({ type: "find", sentence: "s", projectId: null }, { ...d, mode: "slots" });
  expect(client.startFind).toHaveBeenLastCalledWith({ sentence: "s", mode: "slots" });
  await handle({ type: "scan", projectId: ID, maxClaims: 3, maxAudit: 4 }, { ...d, mode: "slots" });
  expect((client as any).startScan).toHaveBeenLastCalledWith({ paper: "overleaf:0123456789abcdef01234567", project_id: "P1", max_claims: 3, max_audit: 4, mode: "slots" });
});

test("handle(find/scan) pass the preference fields", async () => {
  const { client, d } = deps();
  (client as any).startFind = vi.fn(async () => "J1");
  (client as any).startScan = vi.fn(async () => "J2");
  const preference = prefFields("custom", ["recent", "ccf_a"]);
  await handle({ type: "find", sentence: "s", projectId: null }, { ...d, preference });
  expect(client.startFind).toHaveBeenLastCalledWith({
    sentence: "s", preferences: true, preference_preset: "custom", preference_order: ["recent", "ccf_a"],
  });
  await handle({ type: "scan", projectId: ID, maxClaims: 3, maxAudit: 4 }, { ...d, preference: prefFields("off", []) });
  expect((client as any).startScan).toHaveBeenLastCalledWith({ paper: "overleaf:0123456789abcdef01234567", project_id: "P1", max_claims: 3, max_audit: 4, preferences: false });
  await handle({ type: "find", sentence: "s", projectId: null }, { ...d, preference: prefFields("server", []) });
  expect(client.startFind).toHaveBeenLastCalledWith({ sentence: "s" });
});

test("prefFields maps each choice to request fields", () => {
  expect(prefFields("server", ["ccf_a"])).toEqual({});
  expect(prefFields("off", ["ccf_a"])).toEqual({ preferences: false });
  expect(prefFields("default", [])).toEqual({ preferences: true, preference_preset: "default" });
  expect(prefFields("recent_top", [])).toEqual({ preferences: true, preference_preset: "recent_top" });
  expect(prefFields("custom", [])).toEqual({ preferences: false });
  expect(normalizePreset("bogus")).toBe("server");
  expect(normalizeOrder(["recent", "recent", "nope", "ccf_a"])).toEqual(["recent", "ccf_a"]);
  expect(normalizeOrder(undefined)).toEqual(["co_cited", "ccf_a", "recent", "cited"]);
});

test("the options page has the ranking preference menu", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const html = fs.readFileSync(path.resolve(__dirname, "../src/options.html"), "utf8");
  expect(html).toMatch(/id="prefPreset"/);
  expect(html).toMatch(/<option value="custom">Custom order<\/option>/);
});

test("handle(find/scan) omit the mode for auto", async () => {
  const { client, d } = deps();
  (client as any).startFind = vi.fn(async () => "J1");
  (client as any).startScan = vi.fn(async () => "J2");
  await handle({ type: "find", sentence: "s", projectId: null }, { ...d, mode: "auto" });
  expect(client.startFind).toHaveBeenLastCalledWith({ sentence: "s" });
  await handle({ type: "scan", projectId: ID, maxClaims: 3, maxAudit: 4 }, { ...d, mode: "auto" });
  expect((client as any).startScan).toHaveBeenLastCalledWith({ paper: "overleaf:0123456789abcdef01234567", project_id: "P1", max_claims: 3, max_audit: 4 });
});

test("renderFind shows slot notes, check_needed text and the unverified tag", () => {
  const el = renderFind(document, findRes([pslot({ status: "check_needed",
    notes: ["ambiguous: 'CFS' names two different works; both are listed"],
    candidates: [cand({ identity: "unverified" })] })]));
  expect(el.textContent).toContain("Found candidates but could not confirm them — check: ambiguous: 'CFS'");
  expect(el.textContent).toContain("identity not verified");
  const el2 = renderFind(document, findRes([pslot({ status: "found",
    notes: ["what the sentence says about it was not checked (abstract only)", "existing key: k"],
    candidates: [cand({ identity: "verified" })] })]));
  const notes = Array.from(el2.querySelectorAll("p.note")).map((p) => p.textContent);
  expect(notes).toEqual(["what the sentence says about it was not checked (abstract only)"]);
});
